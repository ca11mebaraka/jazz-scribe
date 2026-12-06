#!/usr/bin/env python3
"""Seed sealed probe-v5 (n5*); burn contaminated probe-v4 n4* → hard-dev."""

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


def seed_probe_v5() -> list[str]:
    ids: list[str] = []

    def add(cid: str, **kw: object) -> None:
        _write(cid, **kw)  # type: ignore[arg-type]
        ids.append(cid)

    # Anchor: 2026-12-14 Monday Moscow (Z timestamps = same civil day UTC morning).
    add(
        "n501_day_after_tomorrow_lunch",
        participants=[{"name": "Катя"}, {"name": "Лёша"}],
        transcript="""
[2026-12-14T09:00:00Z] Лёша: Тема — акт приёмки.
[2026-12-14T09:01:00Z] Лёша: Решили закрыть акт на этой неделе.
[2026-12-14T09:02:00Z] Катя: я скину акт послезавтра к обеду.
""",
        expected={
            "id": "n501_day_after_tomorrow_lunch",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["акт"],
            "decisions": [{"must_include": ["акт"]}],
            "action_items": [
                {
                    "must_include": ["акт"],
                    "owner": "Катя",
                    "deadline_must_include": ["2026-12-16"],
                }
            ],
        },
        notes="PROBE-v5 sealed: phrases 1,21. Anchor Mon 2026-12-14.",
    )

    add(
        "n502_next_week_tuesday",
        participants=[{"name": "Ира"}, {"name": "Боря"}],
        transcript="""
[2026-12-14T10:00:00Z] Ира: Тема — правки в договоре.
[2026-12-14T10:01:00Z] Ира: Решили внести правки.
[2026-12-14T10:02:00Z] Боря: сделаю правки на следующей неделе во вторник.
""",
        expected={
            "id": "n502_next_week_tuesday",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["правк"],
            "decisions": [{"must_include": ["правк"]}],
            "action_items": [
                {
                    "must_include": ["правк"],
                    "owner": "Боря",
                    "deadline_must_include": ["2026-12-22"],
                }
            ],
        },
        notes="PROBE-v5: phrase 2.",
    )

    add(
        "n503_by_monday_reconcile",
        participants=[{"name": "Катя"}, {"name": "Саша"}, {"name": "Лёша"}],
        transcript="""
[2026-12-14T11:00:00Z] Лёша: Тема — сверка.
[2026-12-14T11:01:00Z] Лёша: Решили закрыть сверку.
[2026-12-14T11:02:00Z] Лёша: Катя, возьми пожалуйста сверку — к понедельнику, без вариантов.
[2026-12-14T11:03:00Z] Лёша: поручаем это Саше из финансов — до конца месяца пришлют акт сверки.
""",
        expected={
            "id": "n503_by_monday_reconcile",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["сверк"],
            "decisions": [{"must_include": ["сверк"]}],
            "action_items": [
                {
                    "must_include": ["сверк"],
                    "owner": "Катя",
                    "deadline_must_include": ["2026-12-21"],
                },
                {
                    "must_include": ["акт"],
                    "owner": "Саша",
                    "deadline_must_include": ["2026-12-31"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v5: phrases 3,4,21,23.",
    )

    add(
        "n504_three_days_draft",
        participants=[{"name": "Миша"}, {"name": "Лена"}],
        transcript="""
[2026-12-14T12:00:00Z] Лена: Тема — черновик письма.
[2026-12-14T12:01:00Z] Лена: Решили подготовить черновик.
[2026-12-14T12:02:00Z] Миша: отправлю черновик через три дня.
""",
        expected={
            "id": "n504_three_days_draft",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["черновик"],
            "decisions": [{"must_include": ["черновик"]}],
            "action_items": [
                {
                    "must_include": ["черновик"],
                    "owner": "Миша",
                    "deadline_must_include": ["2026-12-17"],
                }
            ],
        },
        notes="PROBE-v5: phrases 5,25.",
    )

    add(
        "n505_tonight_tomorrow_morning",
        participants=[{"name": "Nora"}, {"name": "Priya"}],
        transcript="""
[2026-12-14T13:00:00Z] Nora: Topic — sprint review agenda.
[2026-12-14T13:01:00Z] Nora: We decided to lock the agenda today.
[2026-12-14T13:02:00Z] Nora: I'll draft the agenda — повестку кину сегодня вечером.
[2026-12-14T13:03:00Z] Nora: созвон завтра утром — have Priya ping compliance beforehand.
""",
        expected={
            "id": "n505_tonight_tomorrow_morning",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["agenda"],
            "decisions": [{"must_include": ["agenda"]}],
            "action_items": [
                {
                    "must_include": ["agenda"],
                    "owner": "Nora",
                    "deadline_must_include": ["2026-12-14"],
                },
                {
                    "must_include": ["compliance"],
                    "owner": "Priya",
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v5: phrases 6,7,24,26.",
    )

    add(
        "n506_fifteenth_hard",
        participants=[{"name": "Вера"}, {"name": "Олег"}],
        transcript="""
[2026-12-14T14:00:00Z] Вера: Тема — отчёт для совета.
[2026-12-14T14:01:00Z] Вера: Решили сдать отчёт.
[2026-12-14T14:02:00Z] Вера: дедлайн жёсткий — пятнадцатое число, мы с Олегом вдвоём накроем регресс до этого.
""",
        expected={
            "id": "n506_fifteenth_hard",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["отчёт"],
            "decisions": [{"must_include": ["отчёт"]}],
            "action_items": [
                {
                    "must_include": ["регресс"],
                    "owners_any": ["Вера", "Олег"],
                    "deadline_must_include": ["2026-12-15"],
                }
            ],
        },
        notes="PROBE-v5: phrases 8,27.",
    )

    add(
        "n507_wed_night_thu_cob",
        participants=[{"name": "Тимур"}, {"name": "Аня"}],
        transcript="""
[2026-12-14T15:00:00Z] Аня: Тема — релиз заметок.
[2026-12-14T15:01:00Z] Аня: Решили выпустить заметки.
[2026-12-14T15:02:00Z] Тимур: успею к среде ближе к ночи.
[2026-12-14T15:03:00Z] Аня: legal review — by Thursday close of business.
""",
        expected={
            "id": "n507_wed_night_thu_cob",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["замет"],
            "decisions": [{"must_include": ["замет"]}],
            "action_items": [
                {
                    "must_include": ["замет"],
                    "owner": "Тимур",
                    "deadline_must_include": ["2026-12-16"],
                    "optional": True,
                },
                {
                    "must_include": ["legal"],
                    "deadline_must_include": ["2026-12-17"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v5: phrases 9,10. At least one deadline scored.",
    )

    add(
        "n508_next_friday_en",
        participants=[{"name": "Maya"}, {"name": "Tim"}],
        transcript="""
[2026-12-14T16:00:00Z] Maya: Topic — release notes.
[2026-12-14T16:01:00Z] Maya: We decided to ship notes this cycle.
[2026-12-14T16:02:00Z] Tim: I'll ship notes next Friday morning.
""",
        expected={
            "id": "n508_next_friday_en",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["notes"],
            "decisions": [{"must_include": ["notes"]}],
            "action_items": [
                {
                    "must_include": ["notes"],
                    "owner": "Tim",
                    "deadline_must_include": ["2026-12-25"],
                }
            ],
        },
        notes="PROBE-v5: phrase 11.",
    )

    add(
        "n509_early_next_week",
        participants=[{"name": "Лена"}, {"name": "Боря"}],
        transcript="""
[2026-12-14T17:00:00Z] Лена: Тема — возврат к дизайну.
[2026-12-14T17:01:00Z] Лена: Решили вернуться к дизайну.
[2026-12-14T17:02:00Z] Лена: это на мне с Борей — вернёмся в начале следующей недели.
""",
        expected={
            "id": "n509_early_next_week",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["дизайн"],
            "decisions": [{"must_include": ["дизайн"]}],
            "action_items": [
                {
                    "must_include": ["дизайн"],
                    "owners_any": ["Лена", "Боря"],
                    "deadline_must_include": ["2026-12-21"],
                }
            ],
        },
        notes="PROBE-v5: phrases 12,22.",
    )

    add(
        "n510_in_a_week_file",
        participants=[{"name": "Паша"}],
        transcript="""
[2026-12-14T18:00:00Z] Паша: Тема — перенос файла.
[2026-12-14T18:01:00Z] Паша: Решили переложить файл в архив.
[2026-12-14T18:02:00Z] Паша: переложу файл через неделю примерно.
""",
        expected={
            "id": "n510_in_a_week_file",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["файл"],
            "decisions": [{"must_include": ["файл"]}],
            "action_items": [
                {
                    "must_include": ["файл"],
                    "owner": "Паша",
                    "deadline_must_include": ["2026-12-21"],
                }
            ],
        },
        notes="PROBE-v5: phrase 13.",
    )

    add(
        "n511_friday_lunch_layout",
        participants=[{"name": "Ника"}, {"name": "Глеб"}],
        transcript="""
[2026-12-14T19:00:00Z] Ника: Тема — макет лендинга.
[2026-12-14T19:01:00Z] Ника: Решили отдать макет.
[2026-12-14T19:02:00Z] Глеб: отдам макет до обеда в пятницу.
""",
        expected={
            "id": "n511_friday_lunch_layout",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["макет"],
            "decisions": [{"must_include": ["макет"]}],
            "action_items": [
                {
                    "must_include": ["макет"],
                    "owner": "Глеб",
                    "deadline_must_include": ["2026-12-18"],
                }
            ],
        },
        notes="PROBE-v5: phrase 14.",
    )

    add(
        "n512_wed_afternoon_link",
        participants=[{"name": "Юля"}],
        transcript="""
[2026-12-14T20:00:00Z] Юля: Тема — демо-созвон.
[2026-12-14T20:01:00Z] Юля: Решили провести демо в среду.
[2026-12-14T20:02:00Z] Юля: созвонимся в среду после обеда — я пришлю ссылку заранее утром в среду.
""",
        expected={
            "id": "n512_wed_afternoon_link",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["демо"],
            "decisions": [{"must_include": ["демо"]}],
            "action_items": [
                {
                    "must_include": ["ссылк"],
                    "owner": "Юля",
                    "deadline_must_include": ["2026-12-16"],
                }
            ],
        },
        notes="PROBE-v5: phrase 15.",
    )

    add(
        "n513_jan9_quarter_weekend",
        participants=[{"name": "Рома"}, {"name": "Катя"}],
        transcript="""
[2026-12-14T21:00:00Z] Рома: Тема — квартальный план.
[2026-12-14T21:01:00Z] Рома: Решили закрыть квартальный план.
[2026-12-14T21:02:00Z] Катя: закрою задачу к девятому января.
[2026-12-14T21:03:00Z] Рома: финалим к концу квартала; допилю хвосты на выходных.
""",
        expected={
            "id": "n513_jan9_quarter_weekend",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["квартал"],
            "decisions": [{"must_include": ["квартал"]}],
            "action_items": [
                {
                    "must_include": ["задач"],
                    "owner": "Катя",
                    "deadline_must_include": ["2027-01-09"],
                },
                {
                    "must_include": ["финал"],
                    "deadline_must_include": ["2026-12-31"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v5: phrases 16,17,18.",
    )

    add(
        "n514_tomorrow_afternoon_midnight_fp",
        participants=[{"name": "Дима"}, {"name": "Ася"}],
        transcript="""
[2026-12-14T22:00:00Z] Ася: Тема — сборка.
[2026-12-14T22:01:00Z] Ася: Решили выложить сборку.
[2026-12-14T22:02:00Z] Дима: жду ответ после обеда завтра; выложу сборку в полночь со среды на четверг.
[2026-12-14T22:03:00Z] Ася: если бы было время, я бы закрыл долги к понедельнику.
[2026-12-14T22:04:00Z] Дима: в шутку: удалим прод в полночь.
[2026-12-14T22:05:00Z] Ася: надо бы когда-нибудь навести порядок в архиве.
[2026-12-14T22:06:00Z] Дима: кажется решили… хотя стоп, ещё обсудим.
[2026-12-14T22:07:00Z] Ася: ответственный — дежурная смена, пусть мониторит.
""",
        expected={
            "id": "n514_tomorrow_afternoon_midnight_fp",
            "split": "probe",
            "role": "probe",
            "difficulty": "hard",
            "style": "probe_v5",
            "topic_must_include": ["сборк"],
            "decisions": [{"must_include": ["сборк"]}],
            "action_items": [
                {
                    "must_include": ["сборк"],
                    "owner": "Дима",
                    "deadline_must_include": ["2026-12-17"],
                },
                {
                    "must_include": ["ответ"],
                    "deadline_must_include": ["2026-12-15"],
                    "optional": True,
                },
            ],
            "forbidden_must_not_include": ["удалим прод", "долги к понедельнику"],
        },
        notes="PROBE-v5: phrases 19,20,28–32 (FP).",
    )

    return ids


def burn_probe_v4() -> list[str]:
    burned: list[str] = []
    for path in sorted(GOLDEN.glob("n4*/expected.protocol.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["split"] = "dev"
        data["role"] = "dev"
        data["difficulty"] = "hard"
        data["burned_probe"] = "v4"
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
        "version": 9,
        "count": len(cases),
        "privacy": "synthetic-only",
        "roles": {
            "dev": "tuning (burned probe-v2/v3/v4)",
            "validation": "threshold & CI floors",
            "test": "frozen until release",
            "probe": "blind anti-overfit probe-v5 (n5*); v4 burned — contaminated by ITN fix",
        },
        "splits": splits,
        "cases": cases,
    }
    (GOLDEN / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    ids = seed_probe_v5()
    burned = burn_probe_v4()
    rebuild_manifest()
    print("probe_v5:", ", ".join(ids))
    print("burned_v4:", ", ".join(burned))


if __name__ == "__main__":
    main()
