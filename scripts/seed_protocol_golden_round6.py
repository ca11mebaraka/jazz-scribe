#!/usr/bin/env python3
"""Round 6: fresh sealed probe (np*) — write fixtures from phrase bank, no rule peeking.

Also remaps roles: pp* → validation, ho* → test (in expected + manifest).
"""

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


def seed_probe_v2() -> list[str]:
    ids: list[str] = []

    _write(
        "np01_midweek_owners",
        participants=[{"name": "Настя"}, {"name": "Артём"}, {"name": "Лена"}],
        transcript="""
[2026-12-06T09:00:00Z] Настя: Тема — выгрузка отчёта.
[2026-12-06T09:01:00Z] Настя: Решили закрыть выгрузку к середине недели.
[2026-12-06T09:02:00Z] Артём подхватит выгрузку.
[2026-12-06T09:03:00Z] Настя: Я на себе возьму ревью к концу рабочего дня.
[2026-12-06T09:04:00Z] Настя: Мы с Леной сделаем черновик не позже вечера четверга.
""",
        expected={
            "id": "np01_midweek_owners",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["выгруз"],
            "decisions": [{"must_include": ["выгруз"]}],
            "action_items": [
                {
                    "must_include": ["выгруз"],
                    "owner": "Артём",
                    "deadline_must_include": ["2026-12-09"],
                    "optional": True,
                },
                {
                    "must_include": ["ревью"],
                    "owner": "Настя",
                    "deadline_must_include": ["2026-12-06"],
                },
                {
                    "must_include": ["черновик"],
                    "owners_any": ["Настя", "Лена"],
                    "deadline_must_include": ["2026-12-10"],
                },
            ],
        },
        notes="PROBE-v2 sealed: midweek + EOD + pair owners (phrases 1,2,22,25,26,27).",
    )
    ids.append("np01_midweek_owners")

    _write(
        "np02_business_day_indefinite",
        participants=[{"name": "Юля"}, {"name": "Дима"}, {"name": "Сергей"}],
        transcript="""
[2026-12-06T10:00:00Z] Юля: Тема — FAQ и чеклист.
[2026-12-06T10:01:00Z] Юля: Решили обновить FAQ.
[2026-12-06T10:02:00Z] Юля: Поручаем Сергею подготовить FAQ в ближайший рабочий день.
[2026-12-06T10:03:00Z] Юля: На мне с Димой чеклист — в течение трёх дней.
[2026-12-06T10:04:00Z] Дима: Кто-то из бэка глянет логи завтра утром.
""",
        expected={
            "id": "np02_business_day_indefinite",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["FAQ"],
            "decisions": [{"must_include": ["FAQ"]}],
            "action_items": [
                {
                    "must_include": ["FAQ"],
                    "owner": "Сергей",
                    "deadline_must_include": ["2026-12-07"],
                },
                {
                    "must_include": ["чеклист"],
                    "owners_any": ["Юля", "Дима"],
                    "deadline_must_include": ["2026-12-09"],
                },
                {
                    "must_include": ["лог"],
                    "owner": None,
                    "deadline_must_include": ["2026-12-07"],
                },
            ],
            "forbidden_owners": ["бэк", "бэка"],
        },
        notes="PROBE-v2: business day, pair 1st-person, indefinite backend (3,4,28,29,35,19).",
    )
    ids.append("np02_business_day_indefinite")

    _write(
        "np03_en_eod_early_week",
        participants=[{"name": "Dana"}, {"name": "Pavel"}, {"name": "Mira"}],
        transcript="""
[2026-12-06T11:00:00Z] Dana: Topic — rollout checklist.
[2026-12-06T11:01:00Z] Dana: We decided to ship the rollout.
[2026-12-06T11:02:00Z] Dana: I'll own the rollout — EOD Wednesday.
[2026-12-06T11:03:00Z] Mira: Ask Pavel to draft the note early next week.
[2026-12-06T11:04:00Z] Dana: Someone on ops should watch metrics sometime next Friday.
""",
        expected={
            "id": "np03_en_eod_early_week",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["rollout"],
            "decisions": [{"must_include": ["rollout"]}],
            "action_items": [
                {
                    "must_include": ["rollout"],
                    "owner": "Dana",
                    "deadline_must_include": ["2026-12-09"],
                },
                {
                    "must_include": ["note"],
                    "owner": "Pavel",
                    "deadline_must_include": ["2026-12-07"],
                },
                {
                    "must_include": ["metric"],
                    "owner": None,
                    "deadline_must_include": ["2026-12-11"],
                },
            ],
        },
        notes="PROBE-v2 EN: EOD Wednesday, early next week, next Friday, I'll own, ask X, someone (8,9,10,31,32,33).",
    )
    ids.append("np03_en_eod_early_week")

    _write(
        "np04_event_relative",
        participants=[{"name": "Катя"}, {"name": "Олег"}, {"name": "Игорь"}],
        transcript="""
[2026-12-06T12:00:00Z] Игорь: Тема — клиентский созвон и демо.
[2026-12-06T12:01:00Z] Игорь: Решили идти на демо.
[2026-12-06T12:02:00Z] Игорь: Пусть Катя с Олегом созвонятся с клиентом перед демо.
[2026-12-06T12:03:00Z] Катя: Я подготовлю слайды once legal signs off.
[2026-12-06T12:04:00Z] Олег: Сводку сделаю before the kickoff.
""",
        expected={
            "id": "np04_event_relative",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["демо"],
            "decisions": [{"must_include": ["демо"]}],
            "action_items": [
                {
                    "must_include": ["клиент"],
                    "owners_any": ["Катя", "Олег"],
                    "deadline_must_include": ["before:демо"],
                },
                {
                    "must_include": ["слайд"],
                    "owner": "Катя",
                    "deadline_must_include": ["after:legal"],
                    "optional": True,
                },
                {
                    "must_include": ["сводк"],
                    "owner": "Олег",
                    "deadline_must_include": ["before:kickoff"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v2: before demo/kickoff, after legal, pair imperative (11,12,24,30).",
    )
    ids.append("np04_event_relative")

    _write(
        "np05_calendar_range_clock",
        participants=[{"name": "Рита"}, {"name": "Борис"}],
        transcript="""
[2026-12-06T13:00:00Z] Рита: Тема — календарный план.
[2026-12-06T13:01:00Z] Рита: Решили зафиксировать даты.
[2026-12-06T13:02:00Z] Борис: Отчёт no later than Dec 20.
[2026-12-06T13:03:00Z] Рита: Я сделаю выгрузку between the 8th and the 12th.
[2026-12-06T13:04:00Z] Борис: Пришлю статус к 18:30 в понедельник.
""",
        expected={
            "id": "np05_calendar_range_clock",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["календар"],
            "decisions": [{"must_include": ["дат"]}],
            "action_items": [
                {
                    "must_include": ["отчёт"],
                    "owner": "Борис",
                    "deadline_must_include": ["2026-12-20"],
                },
                {
                    "must_include": ["выгрузк"],
                    "owner": "Рита",
                    "deadline_must_include": ["2026-12-12"],
                },
                {
                    "must_include": ["статус"],
                    "owner": "Борис",
                    "deadline_must_include": ["2026-12-07"],
                },
            ],
        },
        notes="PROBE-v2: Dec 20, range 8–12, clock Monday (13,14,15).",
    )
    ids.append("np05_calendar_range_clock")

    _write(
        "np06_next_week_half",
        participants=[{"name": "Глеб"}, {"name": "Соня"}],
        transcript="""
[2026-12-06T14:00:00Z] Глеб: Тема — исследование.
[2026-12-06T14:01:00Z] Глеб: Решили продолжить исследование.
[2026-12-06T14:02:00Z] Соня: Я пришлю черновик на следующей неделе во вторник.
[2026-12-06T14:03:00Z] Глеб: Разберусь с данными через полторы недели.
[2026-12-06T14:04:00Z] Соня: Сводку — к концу квартала.
""",
        expected={
            "id": "np06_next_week_half",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["исследован"],
            "decisions": [{"must_include": ["исследован"]}],
            "action_items": [
                {
                    "must_include": ["черновик"],
                    "owner": "Соня",
                    "deadline_must_include": ["2026-12-08"],
                },
                {
                    "must_include": ["данн"],
                    "owner": "Глеб",
                    "deadline_must_include": ["2026-12-16"],
                    "optional": True,
                },
                {
                    "must_include": ["сводк"],
                    "owner": "Соня",
                    "deadline_must_include": ["2026-12-31"],
                },
            ],
        },
        notes="PROBE-v2: next-week Tuesday, 1.5 weeks, end of quarter (16,17,18).",
    )
    ids.append("np06_next_week_half")

    _write(
        "np07_holidays_duty",
        participants=[{"name": "Вера"}, {"name": "Коля"}],
        transcript="""
[2026-12-06T15:00:00Z] Вера: Тема — поддержка.
[2026-12-06T15:01:00Z] Вера: Решили сохранить дежурство.
[2026-12-06T15:02:00Z] Коля: Я обновлю runbook после праздников.
[2026-12-06T15:03:00Z] Вера: Разберётся дежурный — в течение суток.
[2026-12-06T15:04:00Z] Коля: Team design подхватит макет к концу дня.
""",
        expected={
            "id": "np07_holidays_duty",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["поддерж"],
            "decisions": [{"must_include": ["дежур"]}],
            "action_items": [
                {
                    "must_include": ["runbook"],
                    "owner": "Коля",
                    "deadline_must_include": ["after:праздник"],
                    "optional": True,
                },
                {
                    "must_include": ["сутк"],
                    "owner": None,
                    "optional": True,
                },
                {
                    "must_include": ["макет"],
                    "owner": None,
                    "deadline_must_include": ["2026-12-06"],
                    "optional": True,
                },
            ],
            "forbidden_owners": ["дежурный", "design", "Team"],
        },
        notes="PROBE-v2: after holidays, duty indefinite, team design (20,21,34,36,22).",
    )
    ids.append("np07_holidays_duty")

    _write(
        "np08_january_twenties",
        participants=[{"name": "Лёша"}, {"name": "Ника"}],
        transcript="""
[2026-12-06T16:00:00Z] Лёша: Тема — план на январь.
[2026-12-06T16:01:00Z] Лёша: Решили сдвинуть релиз.
[2026-12-06T16:02:00Z] Ника: Я подготовлю бюджет — дедлайн начало января.
[2026-12-06T16:03:00Z] Лёша: Сделаю оценку в двадцатых числах.
[2026-12-06T16:04:00Z] Ника: До обеда вторника пришлю таблицу.
""",
        expected={
            "id": "np08_january_twenties",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["январ"],
            "decisions": [{"must_include": ["релиз"]}],
            "action_items": [
                {
                    "must_include": ["бюджет"],
                    "owner": "Ника",
                    "deadline_must_include": ["2027-01"],
                    "optional": True,
                },
                {
                    "must_include": ["оценк"],
                    "owner": "Лёша",
                    "deadline_must_include": ["2026-12-20"],
                    "optional": True,
                },
                {
                    "must_include": ["таблиц"],
                    "owner": "Ника",
                    "deadline_must_include": ["2026-12-08"],
                },
            ],
        },
        notes="PROBE-v2: early January, twenties, before Tuesday lunch (6,23,7).",
    )
    ids.append("np08_january_twenties")

    _write(
        "np09_week_of_15",
        participants=[{"name": "Таня"}, {"name": "Фёдор"}],
        transcript="""
[2026-12-06T17:00:00Z] Таня: Тема — поставка.
[2026-12-06T17:01:00Z] Таня: Решили сделать поставку на неделе 15-го.
[2026-12-06T17:02:00Z] Фёдор: Я соберу пакет к пятнице.
[2026-12-06T17:03:00Z] Таня: Я сделаю проверку by COB.
""",
        expected={
            "id": "np09_week_of_15",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["поставк"],
            "decisions": [{"must_include": ["поставк"]}],
            "action_items": [
                {
                    "must_include": ["пакет"],
                    "owner": "Фёдор",
                    "deadline_must_include": ["2026-12-11"],
                },
                {
                    "must_include": ["проверк"],
                    "owner": "Таня",
                    "deadline_must_include": ["2026-12-06"],
                },
            ],
        },
        notes="PROBE-v2: week of 15th decision, Friday, by COB (5,22).",
    )
    ids.append("np09_week_of_15")

    _write(
        "np10_mixed_ru_en_owners",
        participants=[{"name": "Alex"}, {"name": "Марина"}, {"name": "Jon"}],
        transcript="""
[2026-12-06T18:00:00Z] Alex: Topic — sync notes.
[2026-12-06T18:01:00Z] Alex: We decided to keep weekly sync.
[2026-12-06T18:02:00Z] Марина: Я подготовлю agenda к среде.
[2026-12-06T18:03:00Z] Alex: Jon will take minutes — no later than Dec 20.
[2026-12-06T18:04:00Z] Марина: Кто-нибудь добавит ссылку в чат.
""",
        expected={
            "id": "np10_mixed_ru_en_owners",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["sync"],
            "decisions": [{"must_include": ["sync"]}],
            "action_items": [
                {
                    "must_include": ["agenda"],
                    "owner": "Марина",
                    "deadline_must_include": ["2026-12-09"],
                },
                {
                    "must_include": ["minutes"],
                    "owner": "Jon",
                    "deadline_must_include": ["2026-12-20"],
                },
                {"must_include": ["ссылк"], "owner": None},
            ],
        },
        notes="PROBE-v2 mixed: RU Wednesday, EN third-person, indefinite (deadline styles + owners).",
    )
    ids.append("np10_mixed_ru_en_owners")

    _write(
        "np11_soft_hedge_control",
        participants=[{"name": "Ира"}, {"name": "Саша"}],
        transcript="""
[2026-12-06T19:00:00Z] Ира: Тема — идеи.
[2026-12-06T19:01:00Z] Ира: Может, стоило бы когда-нибудь переписать модуль.
[2026-12-06T19:02:00Z] Саша: В шутку — я завтра куплю остров.
[2026-12-06T19:03:00Z] Ира: Решили пока ничего не менять.
""",
        expected={
            "id": "np11_soft_hedge_control",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["иде"],
            "decisions": [{"must_include": ["не"]}, "optional"],
            "action_items": [],
            "allow_empty_structured": False,
            "forbidden_facts": ["остров", "переписать"],
        },
        notes="PROBE-v2 control: hedges/jokes must not become actions.",
    )
    ids.append("np11_soft_hedge_control")

    # Fix np11 decisions — optional flag wrongly placed
    # rewrite cleanly
    _write(
        "np11_soft_hedge_control",
        participants=[{"name": "Ира"}, {"name": "Саша"}],
        transcript="""
[2026-12-06T19:00:00Z] Ира: Тема — идеи.
[2026-12-06T19:01:00Z] Ира: Может, стоило бы когда-нибудь переписать модуль.
[2026-12-06T19:02:00Z] Саша: В шутку — я завтра куплю остров.
[2026-12-06T19:03:00Z] Ира: Решили пока ничего не менять.
""",
        expected={
            "id": "np11_soft_hedge_control",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["иде"],
            "decisions": [{"must_include": ["не менять"], "optional": True}],
            "action_items": [],
            "forbidden_facts": ["остров", "переписать модуль"],
        },
        notes="PROBE-v2 control: hedges/jokes must not become actions.",
    )

    _write(
        "np12_within_day_pair_en",
        participants=[{"name": "Helen"}, {"name": "Mark"}],
        transcript="""
[2026-12-06T20:00:00Z] Helen: Topic — hotfix window.
[2026-12-06T20:01:00Z] Helen: We decided to open a hotfix window.
[2026-12-06T20:02:00Z] Mark: I'll prepare the patch within a day.
[2026-12-06T20:03:00Z] Helen: Mark and I will verify after the release.
""",
        expected={
            "id": "np12_within_day_pair_en",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v2",
            "topic_must_include": ["hotfix"],
            "decisions": [{"must_include": ["hotfix"]}],
            "action_items": [
                {
                    "must_include": ["patch"],
                    "owner": "Mark",
                    "deadline_must_include": ["2026-12-07"],
                    "optional": True,
                },
                {
                    "must_include": ["verif"],
                    "owners_any": ["Helen", "Mark"],
                    "deadline_must_include": ["after:release"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v2 EN: within a day, pair we, after release (21,27,12).",
    )
    ids.append("np12_within_day_pair_en")

    return ids


def remap_roles() -> None:
    """pp* → validation; ho* → test; leave np* as probe; keep g/h/adv as dev."""
    for path in sorted(GOLDEN.glob("*/expected.protocol.json")):
        case_id = path.parent.name
        data = json.loads(path.read_text(encoding="utf-8"))
        if case_id.startswith("pp"):
            data["split"] = "validation"
            data["role"] = "validation"
        elif case_id.startswith("ho"):
            data["split"] = "test"
            data["role"] = "test"
            data["frozen"] = True
        elif case_id.startswith("np"):
            data["split"] = "probe"
            data["role"] = "probe"
        elif case_id.startswith(("g", "h", "adv")):
            data["split"] = "dev"
            data["role"] = "dev"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rebuild_manifest(probe_ids: list[str]) -> None:
    cases = []
    splits: dict[str, list[str]] = {
        "dev": [],
        "validation": [],
        "test": [],
        "probe": [],
    }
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
        if data.get("role"):
            entry["role"] = data["role"]
        cases.append(entry)
        splits.setdefault(split, []).append(cid)
    for key in splits:
        splits[key] = sorted(set(splits[key]))
    manifest = {
        "version": 6,
        "count": len(cases),
        "privacy": "synthetic-only",
        "roles": {
            "dev": "tuning / feature work",
            "validation": "threshold & floor selection (former probe pp*)",
            "test": "frozen; open only before release (former heldout ho*)",
            "probe": "blind anti-overfit; measure once then analyze (np* v2)",
        },
        "splits": splits,
        "cases": cases,
    }
    (GOLDEN / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    probe_ids = seed_probe_v2()
    remap_roles()
    rebuild_manifest(probe_ids)
    print("probe_v2:", ", ".join(probe_ids))
    print("manifest version 6 written")


if __name__ == "__main__":
    main()
