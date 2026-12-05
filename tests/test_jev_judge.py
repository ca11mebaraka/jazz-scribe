"""Unit tests for Jev protocol judge (mocked HTTP; no live key required)."""

from __future__ import annotations

import json
from pathlib import Path

from jazz_scribe.jev.client import JevClient, JevClientError
from jazz_scribe.jev.config import JevConfig
from jazz_scribe.jev.judge import run_protocol_judge
from jazz_scribe.jev.score import score_case


def test_score_case_pass_and_fail() -> None:
    scored = score_case(
        case_id="x",
        answers={
            "covers": {"type": "noul", "noul": 0.95},
            "halluc": {"type": "noul", "noul": 0.05},
        },
        expect={"covers.noul_min": 0.8, "halluc.noul_max": 0.3},
    )
    assert scored.status == "pass"

    scored_fail = score_case(
        case_id="x",
        answers={
            "covers": {"type": "noul", "noul": 0.1},
            "halluc": {"type": "noul", "noul": 0.9},
        },
        expect={"covers.noul_min": 0.8, "halluc.noul_max": 0.3},
    )
    assert scored_fail.status == "fail"


def test_jev_client_decide_mocked(monkeypatch) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key-not-real")

    def transport(url: str, body: bytes, headers: dict[str, str], timeout: float):
        assert url.endswith("/decisions")
        assert "Authorization" in headers
        payload = json.loads(body.decode("utf-8"))
        assert payload["model"] == "~typesafe/jev-latest"
        assert isinstance(payload["state"], str)
        assert isinstance(payload["questions"], dict)
        resp = {
            "id": "sel-aig-test",
            "object": "decisions",
            "model": "typesafe/jev-1.14",
            "answers": {"covers_demo": {"type": "noul", "noul": 0.99}},
            "usage": {"input_tokens": 10, "output_tokens": 2, "total_tokens": 12},
        }
        return 200, json.dumps(resp).encode("utf-8")

    client = JevClient(JevConfig(), transport=transport)
    result = client.decide(
        state={"a": 1},
        questions={"covers_demo": {"type": "noul", "instructions": "yes?"}},
    )
    assert result.model == "typesafe/jev-1.14"
    assert result.answers["covers_demo"]["noul"] == 0.99
    assert result.usage["total_tokens"] == 12


def test_jev_client_http_error_no_secret_leak(monkeypatch) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "super-secret-key-value")

    def transport(url: str, body: bytes, headers: dict[str, str], timeout: float):
        return 422, json.dumps(
            {
                "error": {
                    "code": "model_inactive",
                    "message": "use /v1/decisions",
                }
            }
        ).encode()

    client = JevClient(JevConfig(), transport=transport)
    try:
        client.decide(
            state="x",
            questions={"q": {"type": "noul", "instructions": "y"}},
        )
        raise AssertionError("expected error")
    except JevClientError as exc:
        msg = str(exc)
        assert "super-secret-key-value" not in msg
        assert "422" in msg
        assert "model_inactive" in msg


def test_run_protocol_judge_skips_without_key(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    case = {
        "id": "c1",
        "state": {"reference_actions": ["a"], "protocol": {"actions": ["a"]}},
        "questions": {
            "covers": {"type": "noul", "instructions": "cover?"}
        },
        "expect": {"covers.noul_min": 0.8},
    }
    (tmp_path / "c1.json").write_text(
        json.dumps(case, ensure_ascii=False), encoding="utf-8"
    )
    result = run_protocol_judge(cases_dir=tmp_path, require_key=True)
    assert result.skipped is True
    assert result.pass_ is True


def test_run_protocol_judge_mocked(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key-not-real")
    case = {
        "id": "protocol_action_cover_01",
        "state": {
            "reference_actions": ["Согласовать дату демо с Антоном"],
            "protocol": {"actions": ["Согласовать дату демо с Антоном"]},
        },
        "questions": {
            "covers_demo": {
                "type": "noul",
                "instructions": "Does protocol cover reference?",
            },
            "hallucinated_extra": {
                "type": "noul",
                "instructions": "Any invented commitment?",
            },
        },
        "expect": {
            "covers_demo.noul_min": 0.8,
            "hallucinated_extra.noul_max": 0.3,
        },
    }
    (tmp_path / "protocol_action_cover_01.json").write_text(
        json.dumps(case, ensure_ascii=False), encoding="utf-8"
    )

    def transport(url: str, body: bytes, headers: dict[str, str], timeout: float):
        resp = {
            "id": "sel-aig-test",
            "object": "decisions",
            "model": "typesafe/jev-1.14",
            "answers": {
                "covers_demo": {"type": "noul", "noul": 0.99},
                "hallucinated_extra": {"type": "noul", "noul": 0.04},
            },
            "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
        }
        return 200, json.dumps(resp).encode("utf-8")

    client = JevClient(JevConfig(), transport=transport)
    result = run_protocol_judge(client=client, cases_dir=tmp_path, require_key=True)
    assert result.skipped is False
    assert result.pass_ is True
    assert result.cases[0].status == "pass"
    assert "test-key-not-real" not in json.dumps(result.to_dict())
