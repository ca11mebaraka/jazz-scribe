#!/usr/bin/env python3
"""Round 5: deadline/owner generalization + cancel/status fixtures (hard-dev)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "testdata" / "protocol" / "golden"


def _write(case: str, *, transcript: str, participants: list[dict], expected: dict, notes: str) -> None:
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


def main() -> None:
    _write(
        "h15_deadline_patterns",
        participants=[{"name": "Оля"}, {"name": "Тимур"}],
        transcript="""
[2026-12-06T10:00:00Z] Оля: Тема — релизный чеклист.
[2026-12-06T10:01:00Z] Оля: Решили закрыть чеклист к концу дня.
[2026-12-06T10:02:00Z] Тимур: Я подготовлю раздел рисков на следующей неделе в понедельник.
[2026-12-06T10:03:00Z] Оля: Возьму сводку после релиза.
[2026-12-06T10:04:00Z] Тимур: Сделаю выгрузку с 10.12 по 15.12.
""",
        expected={
            "id": "h15_deadline_patterns",
            "split": "dev",
            "difficulty": "hard",
            "style": "relative_deadlines",
            "topic_must_include": ["чеклист"],
            "decisions": [{"must_include": ["чеклист"]}],
            "action_items": [
                {
                    "must_include": ["риск"],
                    "owner": "Тимур",
                    "deadline_must_include": ["2026-12-07"],
                },
                {
                    "must_include": ["сводк"],
                    "owner": "Оля",
                    "deadline_must_include": ["after:релиза"],
                },
                {
                    "must_include": ["выгрузк"],
                    "owner": "Тимур",
                    "deadline_must_include": ["2026-12-15"],
                },
            ],
        },
        notes="HARD-DEV: generalized deadline patterns (EOD, next-week weekday, after event, range).",
    )

    _write(
        "h16_owner_patterns",
        participants=[{"name": "Иван"}, {"name": "Маша"}, {"name": "Петя"}, {"name": "Кира"}],
        transcript="""
[2026-12-06T11:00:00Z] Кира: Тема — багфикс.
[2026-12-06T11:01:00Z] Кира: Решили чинить сегодня.
[2026-12-06T11:02:00Z] Иван возьмёт воспроизведение до вечера.
[2026-12-06T11:03:00Z] Кира: Я сделаю патч к среде.
[2026-12-06T11:04:00Z] Кира: Кто-нибудь посмотрит логи.
[2026-12-06T11:05:00Z] Маша с Петей подготовят регресс до пятницы.
""",
        expected={
            "id": "h16_owner_patterns",
            "split": "dev",
            "difficulty": "hard",
            "style": "owners",
            "topic_must_include": ["баг"],
            "decisions": [{"must_include": ["чинит"]}],
            "action_items": [
                {
                    "must_include": ["воспроизвед"],
                    "owner": "Иван",
                    "deadline_must_include": ["вечер"],
                },
                {
                    "must_include": ["патч"],
                    "owner": "Кира",
                    "deadline_must_include": ["сред"],
                },
                {"must_include": ["лог"], "owner": None, "optional": True},
                {
                    "must_include": ["регресс"],
                    "owners_any": ["Маша", "Петя"],
                    "deadline_must_include": ["пятниц"],
                },
            ],
        },
        notes="HARD-DEV: 3rd person, 1st person speaker, indefinite, pair «X с Y».",
    )

    _write(
        "h17_action_cancel_status",
        participants=[{"name": "Ник"}, {"name": "Лена"}],
        transcript="""
[2026-12-06T12:00:00Z] Ник: Тема — долги.
[2026-12-06T12:01:00Z] Лена: Я подготовлю миграцию до пятницы.
[2026-12-06T12:02:00Z] Ник: Я возьму документацию до среды.
[2026-12-06T12:03:00Z] Лена: Снимаем задачу по миграции — не делаем.
[2026-12-06T12:04:00Z] Ник: На прошлой встрече документация — сделано.
[2026-12-06T12:05:00Z] Лена: Решили оставить только рефакторинг.
""",
        expected={
            "id": "h17_action_cancel_status",
            "split": "dev",
            "difficulty": "hard",
            "style": "cancel_status",
            "topic_must_include": ["рефактор"],
            "decisions": [{"must_include": ["рефактор"]}],
            "action_items": [
                {
                    "must_include": ["документ"],
                    "owner": "Ник",
                    "deadline_must_include": ["сред"],
                    "optional": True,
                }
            ],
            "forbidden_facts": ["миграц"],
        },
        notes="HARD-DEV: cancel/drop action + past-meeting status update.",
    )

    # refresh manifest
    cases = []
    for p in sorted(GOLDEN.iterdir()):
        if not p.is_dir():
            continue
        exp = p / "expected.protocol.json"
        if not exp.exists():
            continue
        data = json.loads(exp.read_text(encoding="utf-8"))
        cases.append(
            {
                "id": p.name,
                "split": data.get("split", "dev"),
                "difficulty": data.get("difficulty", "easy"),
                "style": data.get("style"),
            }
        )
    splits: dict[str, list[str]] = {}
    for c in cases:
        splits.setdefault(str(c["split"]), []).append(c["id"])
    manifest = {
        "version": 5,
        "count": len(cases),
        "privacy": "synthetic-only",
        "splits": splits,
        "cases": cases,
        "policy": {
            "heldout": "Do not tune extractive/prompt rules against held-out cases.",
            "probe": "Paraphrase probes measure overfit; do not tune against probe.",
            "dev_hard": "Hard-dev may be used for one-lever improvements.",
        },
    }
    (GOLDEN / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("round5:", {k: len(v) for k, v in splits.items()}, "total", len(cases))


if __name__ == "__main__":
    main()
