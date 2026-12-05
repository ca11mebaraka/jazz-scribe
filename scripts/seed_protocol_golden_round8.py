#!/usr/bin/env python3
"""Round 8: burn n3*→dev; seed sealed probe-v4 (n4*); remap roles."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "testdata" / "protocol" / "golden"


def _write(
    case: str,
    *,
    transcript: str,
    participants: list[dict],
    expected: dict,
    notes: str,
) -> None:
    d = GOLDEN / case
    d.mkdir(parents=True, exist_ok=True)
    (d / "transcript.txt").write_text(transcript.strip() + "\n", encoding="utf-8")
    (d / "participants.json").write_text(
        json.dumps(participants, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (d / "expected.protocol.json").write_text(
        json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (d / "notes.md").write_text(notes.strip() + "\n", encoding="utf-8")


def seed_probe_v4() -> list[str]:
    ids: list[str] = []

    def add(cid: str, **kw: object) -> None:
        _write(cid, **kw)  # type: ignore[arg-type]
        ids.append(cid)

    add(
        "n401_midweek_address",
        participants=[{"name": "Аня"}, {"name": "Лина"}, {"name": "Коля"}],
        transcript="""
[2026-12-06T09:00:00Z] Аня: Тема — выгрузка метрик.
[2026-12-06T09:01:00Z] Аня: Решили закрыть выгрузку на этой неделе.
[2026-12-06T09:02:00Z] Аня: Лина, забери пожалуйста выгрузку — к серединке недели.
[2026-12-06T09:03:00Z] Аня: Сводка — это на нас с Колей.
""",
        expected={
            "id": "n401_midweek_address",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["выгрузк"],
            "decisions": [{"must_include": ["выгрузк"]}],
            "action_items": [
                {
                    "must_include": ["выгрузк"],
                    "owner": "Лина",
                    "deadline_must_include": ["2026-12-09"],
                },
                {
                    "must_include": ["сводк"],
                    "owners_any": ["Аня", "Коля"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v4 sealed: phrases 1,19,20.",
    )

    add(
        "n402_thu_morning_self",
        participants=[{"name": "Игорь"}, {"name": "Юля"}],
        transcript="""
[2026-12-06T10:00:00Z] Юля: Тема — черновик RFC.
[2026-12-06T10:01:00Z] Юля: Решили выпустить черновик.
[2026-12-06T10:02:00Z] Игорь: я как бы… сделаю черновик, закрою в четверг утром, ну или к обеду.
""",
        expected={
            "id": "n402_thu_morning_self",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["черновик"],
            "decisions": [{"must_include": ["черновик"]}],
            "action_items": [
                {
                    "must_include": ["черновик"],
                    "owner": "Игорь",
                    "deadline_must_include": ["2026-12-10"],
                }
            ],
        },
        notes="PROBE-v4: phrases 2,29.",
    )

    add(
        "n403_en_eod_tuesday",
        participants=[{"name": "Maya"}, {"name": "Olga"}, {"name": "Tim"}],
        transcript="""
[2026-12-06T11:00:00Z] Maya: Topic — rollback plan.
[2026-12-06T11:01:00Z] Maya: We decided to keep a rollback plan ready.
[2026-12-06T11:02:00Z] Maya: I'll own the rollback plan by end of day Tuesday.
[2026-12-06T11:03:00Z] Tim: Have Olga ping legal before that.
""",
        expected={
            "id": "n403_en_eod_tuesday",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["rollback"],
            "decisions": [{"must_include": ["rollback"]}],
            "action_items": [
                {
                    "must_include": ["rollback"],
                    "owner": "Maya",
                    "deadline_must_include": ["2026-12-08"],
                },
                {
                    "must_include": ["legal"],
                    "owner": "Olga",
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v4: phrases 7,23,25.",
    )

    add(
        "n404_event_before_after",
        participants=[{"name": "Ника"}, {"name": "Сергей"}],
        transcript="""
[2026-12-06T12:00:00Z] Ника: Тема — заметки к ретро.
[2026-12-06T12:01:00Z] Ника: Решили оформить заметки.
[2026-12-06T12:02:00Z] Сергей: После ретро допилю заметки.
[2026-12-06T12:03:00Z] Ника: А слайды — перед советом директоров.
""",
        expected={
            "id": "n404_event_before_after",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["заметк"],
            "decisions": [{"must_include": ["заметк"]}],
            "action_items": [
                {
                    "must_include": ["заметк"],
                    "owner": "Сергей",
                    "deadline_must_include": ["after:"],
                },
                {
                    "must_include": ["слайд"],
                    "owner": "Ника",
                    "deadline_must_include": ["before:"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v4: phrases 10,11.",
    )

    add(
        "n405_range_delegate",
        participants=[{"name": "Олег"}, {"name": "Тимур"}, {"name": "Марк"}],
        transcript="""
[2026-12-06T13:00:00Z] Олег: Тема — CSV для аудита.
[2026-12-06T13:01:00Z] Олег: Решили отдать CSV.
[2026-12-06T13:02:00Z] Олег: Поручаем это Тимуру; окно с пятнадцатого по семнадцатое.
[2026-12-06T13:03:00Z] Олег: Марк, ну пожалуйста, пришли CSV к среде — запасной вариант.
""",
        expected={
            "id": "n405_range_delegate",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["CSV"],
            "decisions": [{"must_include": ["CSV"]}],
            "action_items": [
                {
                    "must_include": ["CSV"],
                    "owner": "Тимур",
                    "deadline_must_include": ["2026-12-17"],
                },
                {
                    "must_include": ["CSV"],
                    "owner": "Марк",
                    "deadline_must_include": ["2026-12-09"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v4: phrases 6,21,32.",
    )

    add(
        "n406_january_finance",
        participants=[{"name": "Катя"}, {"name": "Боря"}],
        transcript="""
[2026-12-06T14:00:00Z] Катя: Тема — бюджет Q1.
[2026-12-06T14:01:00Z] Катя: Решили зафиксировать черновик бюджета.
[2026-12-06T14:02:00Z] Боря: Mid-January is fine; как только финансы кивнут — обновлю цифры.
""",
        expected={
            "id": "n406_january_finance",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["бюджет"],
            "decisions": [{"must_include": ["бюджет"]}],
            "action_items": [
                {
                    "must_include": ["draft"],
                    "owner": "Боря",
                    "deadline_must_include": ["2027-01"],
                    "optional": True,
                },
                {
                    "must_include": ["цифр"],
                    "owner": "Боря",
                    "deadline_must_include": ["after:"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v4: phrases 9,12.",
    )

    add(
        "n407_cob_monday_pair",
        participants=[{"name": "Юля"}, {"name": "Петя"}, {"name": "Даша"}],
        transcript="""
[2026-12-06T15:00:00Z] Юля: Тема — регресс.
[2026-12-06T15:01:00Z] Юля: Решили накрыть тест до стопа.
[2026-12-06T15:02:00Z] Юля: Мы с Петей вдвоём накроем тест; COB next Monday hard stop.
[2026-12-06T15:03:00Z] Юля: Пусть… эээ… Даша глянет алерты завтра ближе к вечеру.
""",
        expected={
            "id": "n407_cob_monday_pair",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["регресс"],
            "decisions": [{"must_include": ["тест"]}],
            "action_items": [
                {
                    "must_include": ["тест"],
                    "owners_any": ["Юля", "Петя"],
                    "deadline_must_include": ["2026-12-07"],
                },
                {
                    "must_include": ["алерт"],
                    "owner": "Даша",
                    "deadline_must_include": ["2026-12-07"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v4: phrases 8,16,26,27.",
    )

    add(
        "n408_month_end_legal_vibe",
        participants=[{"name": "Лера"}, {"name": "Гриша"}],
        transcript="""
[2026-12-06T16:00:00Z] Лера: Тема — договор.
[2026-12-06T16:01:00Z] Лера: Решили закрыть договор к концу месяца, без продлений.
[2026-12-06T16:02:00Z] Гриша: Я подготовлю пакет к концу месяца.
""",
        expected={
            "id": "n408_month_end_legal_vibe",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["договор"],
            "decisions": [{"must_include": ["договор"]}],
            "action_items": [
                {
                    "must_include": ["пакет"],
                    "owner": "Гриша",
                    "deadline_must_include": ["2026-12-31"],
                }
            ],
        },
        notes="PROBE-v4: phrase 13.",
    )

    add(
        "n409_five_days_duty",
        participants=[{"name": "Саша"}, {"name": "Миша"}],
        transcript="""
[2026-12-06T17:00:00Z] Саша: Тема — статус инцидента.
[2026-12-06T17:01:00Z] Саша: Решили слать статус.
[2026-12-06T17:02:00Z] Миша: Отправлю дней через пять, короче; разберётся бэкенд, кто дежурит.
""",
        expected={
            "id": "n409_five_days_duty",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["статус"],
            "decisions": [{"must_include": ["статус"]}],
            "action_items": [
                {
                    "must_include": ["статус"],
                    "owner": "Миша",
                    "deadline_must_include": ["2026-12-11"],
                }
            ],
        },
        notes="PROBE-v4: phrases 5,22 — duty line is not a named owner.",
    )

    add(
        "n410_soft_ops_fp",
        participants=[{"name": "Ned"}, {"name": "Kim"}],
        transcript="""
[2026-12-06T18:00:00Z] Ned: Topic — wiki and ops jokes.
[2026-12-06T18:01:00Z] Ned: Can somebody from ops restart the worker?
[2026-12-06T18:02:00Z] Kim: Ask support to reopen the ticket someday.
[2026-12-06T18:03:00Z] Ned: If we had time I'd rewrite the monolith by Monday.
[2026-12-06T18:04:00Z] Kim: Joke: let's delete prod tonight.
""",
        expected={
            "id": "n410_soft_ops_fp",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["ops"],
            "decisions": [],
            "action_items": [],
            "forbidden_facts": ["monolith", "delete prod", "переписал"],
        },
        notes="PROBE-v4 FP control: phrases 24,30,33,34.",
    )

    add(
        "n411_hedge_control",
        participants=[{"name": "Вера"}, {"name": "Дима"}],
        transcript="""
[2026-12-06T19:00:00Z] Вера: Тема — wiki.
[2026-12-06T19:01:00Z] Вера: Кажется решили… хотя подождите.
[2026-12-06T19:02:00Z] Дима: Надо бы когда-нибудь навести порядок в wiki.
[2026-12-06T19:03:00Z] Вера: Ответственный — команда роста, в теории.
""",
        expected={
            "id": "n411_hedge_control",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["wiki"],
            "decisions": [],
            "action_items": [],
            "allow_empty_structured": True,
        },
        notes="PROBE-v4 FP: phrases 28,35,36.",
    )

    add(
        "n412_week_of_twenties",
        participants=[{"name": "Артём"}, {"name": "Соня"}],
        transcript="""
[2026-12-06T20:00:00Z] Артём: Тема — релизный план.
[2026-12-06T20:01:00Z] Артём: Решили зафиксировать окно.
[2026-12-06T20:02:00Z] Соня: Я соберу план на неделе 20-го, в районе 22–24 чисел уточню даты.
[2026-12-06T20:03:00Z] Артём: First week of February — черновик roadmap.
""",
        expected={
            "id": "n412_week_of_twenties",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v4",
            "topic_must_include": ["релиз"],
            "decisions": [{"must_include": ["окн"]}],
            "action_items": [
                {
                    "must_include": ["план"],
                    "owner": "Соня",
                    "deadline_must_include": ["2026-12-2"],
                },
                {
                    "must_include": ["roadmap"],
                    "owner": "Артём",
                    "deadline_must_include": ["2027-02"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v4: phrases 14,15,18.",
    )

    return ids


def remap_roles() -> None:
    for path in sorted(GOLDEN.glob("*/expected.protocol.json")):
        case_id = path.parent.name
        data = json.loads(path.read_text(encoding="utf-8"))
        if case_id.startswith("n4"):
            data["split"] = "probe"
            data["role"] = "probe"
            data.pop("frozen", None)
        elif case_id.startswith("n3"):
            data["split"] = "dev"
            data["role"] = "dev"
            data["difficulty"] = "hard"
            data["burned_probe"] = "v3"
            data.pop("frozen", None)
        elif case_id.startswith("np"):
            data["split"] = "dev"
            data["role"] = "dev"
            data["difficulty"] = "hard"
            data["burned_probe"] = data.get("burned_probe") or "v2"
            data.pop("frozen", None)
        elif case_id.startswith("pp"):
            data["split"] = "validation"
            data["role"] = "validation"
        elif case_id.startswith("ho"):
            data["split"] = "test"
            data["role"] = "test"
            data["frozen"] = True
        elif case_id.startswith(("g", "h", "adv")):
            data["split"] = "dev"
            data["role"] = "dev"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rebuild_manifest() -> None:
    cases = []
    splits: dict[str, list[str]] = {"dev": [], "validation": [], "test": [], "probe": []}
    for path in sorted(GOLDEN.glob("*/expected.protocol.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        cid = data.get("id") or path.parent.name
        split = str(data.get("split") or "dev")
        entry = {
            "id": cid,
            "split": split,
            "difficulty": data.get("difficulty") or "easy",
            "style": data.get("style") or "",
        }
        if data.get("frozen"):
            entry["frozen"] = True
        if data.get("burned_probe"):
            entry["burned_probe"] = data["burned_probe"]
        if data.get("role"):
            entry["role"] = data["role"]
        cases.append(entry)
        splits.setdefault(split, []).append(cid)
    for key in splits:
        splits[key] = sorted(set(splits[key]))
    manifest = {
        "version": 8,
        "count": len(cases),
        "privacy": "synthetic-only",
        "roles": {
            "dev": "tuning (includes burned probe-v2 np* and probe-v3 n3*)",
            "validation": "threshold & CI floors (pp*)",
            "test": "frozen until release (ho*)",
            "probe": "blind anti-overfit probe-v4 (n4*); measure once",
        },
        "splits": splits,
        "cases": cases,
    }
    (GOLDEN / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    ids = seed_probe_v4()
    remap_roles()
    rebuild_manifest()
    print("probe_v4:", ", ".join(ids))


if __name__ == "__main__":
    main()
