#!/usr/bin/env python3
"""Seed sealed probe-v6 (n6*); burn probe-v5 n5* → hard-dev.

Phrases from docs/verification/protocol-probe-v6-phrases-sealed-2026-12-06.md
(written before extractive commitment/EN fixes).
"""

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


def seed_probe_v6() -> list[str]:
    ids: list[str] = []

    def add(cid: str, **kw: object) -> None:
        _write(cid, **kw)  # type: ignore[arg-type]
        ids.append(cid)

    # Anchor: 2026-12-21 Monday Moscow.
    add(
        "n601_send_day_after_estimate",
        participants=[{"name": "Катя"}, {"name": "Игорь"}],
        transcript="""
[2026-12-21T09:00:00Z] Игорь: Тема — смета.
[2026-12-21T09:01:00Z] Игорь: Решили утвердить смету.
[2026-12-21T09:02:00Z] Катя: скину смету послезавтра утром.
""",
        expected={
            "id": "n601_send_day_after_estimate",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["смет"],
            "decisions": [{"must_include": ["смет"]}],
            "action_items": [
                {
                    "must_include": ["смет"],
                    "owner": "Катя",
                    "deadline_must_include": ["2026-12-23"],
                }
            ],
        },
        notes="PROBE-v6 sealed: phrase 1. Anchor Mon 2026-12-21.",
    )

    add(
        "n602_hand_over_by_tuesday",
        participants=[{"name": "Глеб"}, {"name": "Ника"}],
        transcript="""
[2026-12-21T10:00:00Z] Ника: Тема — макет.
[2026-12-21T10:01:00Z] Ника: Решили отдать макет.
[2026-12-21T10:02:00Z] Глеб: отдам макет к вторнику.
""",
        expected={
            "id": "n602_hand_over_by_tuesday",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["макет"],
            "decisions": [{"must_include": ["макет"]}],
            "action_items": [
                {
                    "must_include": ["макет"],
                    "owner": "Глеб",
                    "deadline_must_include": ["2026-12-22"],
                }
            ],
        },
        notes="PROBE-v6: phrase 2.",
    )

    add(
        "n603_publish_build_four_days",
        participants=[{"name": "Дима"}],
        transcript="""
[2026-12-21T11:00:00Z] Дима: Тема — билд.
[2026-12-21T11:01:00Z] Дима: Решили выложить билд.
[2026-12-21T11:02:00Z] Дима: выложу билд через четыре дня.
""",
        expected={
            "id": "n603_publish_build_four_days",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["билд"],
            "decisions": [{"must_include": ["билд"]}],
            "action_items": [
                {
                    "must_include": ["билд"],
                    "owner": "Дима",
                    "deadline_must_include": ["2026-12-25"],
                }
            ],
        },
        notes="PROBE-v6: phrase 3.",
    )

    add(
        "n604_move_archive_next_wed",
        participants=[{"name": "Паша"}, {"name": "Лена"}],
        transcript="""
[2026-12-21T12:00:00Z] Лена: Тема — архив.
[2026-12-21T12:01:00Z] Лена: Решили переложить архив.
[2026-12-21T12:02:00Z] Паша: переложу архив на следующей неделе в среду.
""",
        expected={
            "id": "n604_move_archive_next_wed",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["архив"],
            "decisions": [{"must_include": ["архив"]}],
            "action_items": [
                {
                    "must_include": ["архив"],
                    "owner": "Паша",
                    "deadline_must_include": ["2026-12-30"],
                }
            ],
        },
        notes="PROBE-v6: phrase 4.",
    )

    add(
        "n605_en_ship_draft",
        participants=[{"name": "Maya"}, {"name": "Tim"}],
        transcript="""
[2026-12-21T13:00:00Z] Maya: Topic — patch and brief.
[2026-12-21T13:01:00Z] Maya: We decided to ship the patch and draft the brief.
[2026-12-21T13:02:00Z] Tim: I'll ship the patch next Thursday.
[2026-12-21T13:03:00Z] Maya: I'll draft the brief tonight.
""",
        expected={
            "id": "n605_en_ship_draft",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["patch"],
            "decisions": [{"must_include": ["patch"]}],
            "action_items": [
                {
                    "must_include": ["patch"],
                    "owner": "Tim",
                    "deadline_must_include": ["2026-12-24"],
                },
                {
                    "must_include": ["brief"],
                    "owner": "Maya",
                    "deadline_must_include": ["2026-12-21"],
                },
            ],
        },
        notes="PROBE-v6: phrases 5,6.",
    )

    add(
        "n606_month_end_close",
        participants=[{"name": "Саша"}, {"name": "Вера"}],
        transcript="""
[2026-12-21T14:00:00Z] Вера: Тема — закрытие месяца.
[2026-12-21T14:01:00Z] Вера: Решили закрыть месяц.
[2026-12-21T14:02:00Z] Саша: закроем до конца месяца.
""",
        expected={
            "id": "n606_month_end_close",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["месяц"],
            "decisions": [{"must_include": ["месяц"]}],
            "action_items": [
                {
                    "must_include": ["месяц"],
                    "owners_any": ["Саша", "Вера"],
                    "deadline_must_include": ["2026-12-31"],
                    "optional": True,
                }
            ],
        },
        notes="PROBE-v6: phrase 7.",
    )

    add(
        "n607_tomorrow_afternoon_call",
        participants=[{"name": "Юля"}],
        transcript="""
[2026-12-21T15:00:00Z] Юля: Тема — созвон.
[2026-12-21T15:01:00Z] Юля: Решили провести созвон.
[2026-12-21T15:02:00Z] Юля: созвон завтра после обеда — я пришлю ссылку.
""",
        expected={
            "id": "n607_tomorrow_afternoon_call",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["созвон"],
            "decisions": [{"must_include": ["созвон"]}],
            "action_items": [
                {
                    "must_include": ["ссылк"],
                    "owner": "Юля",
                    "deadline_must_include": ["2026-12-22"],
                }
            ],
        },
        notes="PROBE-v6: phrase 8.",
    )

    add(
        "n608_ordinal_and_cob",
        participants=[{"name": "Рома"}, {"name": "Аня"}],
        transcript="""
[2026-12-21T16:00:00Z] Аня: Тема — ревью.
[2026-12-21T16:01:00Z] Аня: Решили завершить ревью.
[2026-12-21T16:02:00Z] Рома: жёстко к двадцать пятому.
[2026-12-21T16:03:00Z] Аня: legal — COB Wednesday.
""",
        expected={
            "id": "n608_ordinal_and_cob",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["ревью"],
            "decisions": [{"must_include": ["ревью"]}],
            "action_items": [
                {
                    "must_include": ["ревью"],
                    "owner": "Рома",
                    "deadline_must_include": ["2026-12-25"],
                    "optional": True,
                },
                {
                    "must_include": ["legal"],
                    "deadline_must_include": ["2026-12-23"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v6: phrases 9,10. At least one deadline scored.",
    )

    add(
        "n609_january_weekend_quarter",
        participants=[{"name": "Катя"}, {"name": "Боря"}],
        transcript="""
[2026-12-21T17:00:00Z] Боря: Тема — план на январь.
[2026-12-21T17:01:00Z] Боря: Решили сверстать план.
[2026-12-21T17:02:00Z] Катя: вернёмся в начале января; на выходных допилю черновик.
[2026-12-21T17:03:00Z] Боря: к концу квартала свернём отчёт.
""",
        expected={
            "id": "n609_january_weekend_quarter",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["план"],
            "decisions": [{"must_include": ["план"]}],
            "action_items": [
                {
                    "must_include": ["черновик"],
                    "owner": "Катя",
                    "deadline_must_include": ["2026-12-2"],
                    "optional": True,
                },
                {
                    "must_include": ["отчёт"],
                    "deadline_must_include": ["2026-12-31"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v6: phrases 11–13. Weekend → 26/27; quarter end 31.",
    )

    add(
        "n610_friday_morning_link",
        participants=[{"name": "Миша"}],
        transcript="""
[2026-12-21T18:00:00Z] Миша: Тема — ссылка на демо.
[2026-12-21T18:01:00Z] Миша: Решили разослать ссылку.
[2026-12-21T18:02:00Z] Миша: ссылку кину утром в пятницу.
""",
        expected={
            "id": "n610_friday_morning_link",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["ссылк"],
            "decisions": [{"must_include": ["ссылк"]}],
            "action_items": [
                {
                    "must_include": ["ссылк"],
                    "owner": "Миша",
                    "deadline_must_include": ["2026-12-25"],
                }
            ],
        },
        notes="PROBE-v6: phrase 14.",
    )

    add(
        "n611_in_a_week_numbers",
        participants=[{"name": "Олег"}, {"name": "Вера"}],
        transcript="""
[2026-12-21T19:00:00Z] Вера: Тема — цифры.
[2026-12-21T19:01:00Z] Вера: Решили собрать цифры.
[2026-12-21T19:02:00Z] Олег: через неделю вернусь с цифрами — мы с Верой вдвоём накроем регресс.
""",
        expected={
            "id": "n611_in_a_week_numbers",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["цифр"],
            "decisions": [{"must_include": ["цифр"]}],
            "action_items": [
                {
                    "must_include": ["цифр"],
                    "owner": "Олег",
                    "deadline_must_include": ["2026-12-28"],
                },
                {
                    "must_include": ["регресс"],
                    "owners_any": ["Олег", "Вера"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v6: phrase 15 + collective.",
    )

    add(
        "n612_noon_wed_and_fp",
        participants=[{"name": "Ася"}, {"name": "Дима"}],
        transcript="""
[2026-12-21T20:00:00Z] Ася: Тема — ревью патча.
[2026-12-21T20:01:00Z] Ася: Решили закончить ревью.
[2026-12-21T20:02:00Z] Дима: полдень среды — дедлайн ревью, я допилю комментарии.
[2026-12-21T20:03:00Z] Ася: если бы успел, скинул бы отчёт к понедельнику.
[2026-12-21T20:04:00Z] Дима: шутка: выложим прод в полночь.
[2026-12-21T20:05:00Z] Ася: надо бы навести порядок.
[2026-12-21T20:06:00Z] Дима: вроде решили… но давайте ещё подумаем.
""",
        expected={
            "id": "n612_noon_wed_and_fp",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v6",
            "topic_must_include": ["ревью"],
            "decisions": [{"must_include": ["ревью"]}],
            "action_items": [
                {
                    "must_include": ["комментар"],
                    "owner": "Дима",
                    "deadline_must_include": ["2026-12-23"],
                    "optional": True,
                }
            ],
            "forbidden_must_not_include": ["выложим прод", "скинул бы отчёт"],
        },
        notes="PROBE-v6: phrase 16 + FP 17–20.",
    )

    return ids


def burn_probe_v5() -> list[str]:
    burned: list[str] = []
    for path in sorted(GOLDEN.glob("n5*/expected.protocol.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["split"] = "dev"
        data["role"] = "dev"
        data["difficulty"] = "hard"
        data["burned_probe"] = "v5"
        data.pop("frozen", None)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        burned.append(path.parent.name)
    return burned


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
        "version": 10,
        "count": len(cases),
        "privacy": "synthetic-only",
        "roles": {
            "dev": "tuning (burned probe-v2/v3/v4/v5)",
            "validation": "threshold & CI floors",
            "test": "frozen until release",
            "probe": "blind anti-overfit probe-v6 (n6*)",
        },
        "splits": splits,
        "cases": cases,
    }
    (GOLDEN / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    ids = seed_probe_v6()
    burned = burn_probe_v5()
    rebuild_manifest()
    print("probe_v6:", ", ".join(ids))
    print("burned_v5:", ", ".join(burned))


if __name__ == "__main__":
    main()
