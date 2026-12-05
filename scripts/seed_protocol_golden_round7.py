#!/usr/bin/env python3
"""Round 7: burn np*→dev; seed sealed probe-v3 (n3*); remap roles."""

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


def seed_probe_v3() -> list[str]:
    ids: list[str] = []

    def add(cid: str, **kw: object) -> None:
        _write(cid, **kw)  # type: ignore[arg-type]
        ids.append(cid)

    add(
        "n301_oral_midweek",
        participants=[{"name": "Олег"}, {"name": "Ира"}, {"name": "Саша"}],
        transcript="""
[2026-12-06T09:00:00Z] Олег: Тема — чеклист релиза, короче.
[2026-12-06T09:01:00Z] Олег: Решили закрыть чеклист.
[2026-12-06T09:02:00Z] Олег: эээ… ну давай типа к среде, ладно? Саша, пожалуйста, закрой тикет.
[2026-12-06T09:03:00Z] Олег: Это на мне… точнее на нас с Ирой — сводка.
""",
        expected={
            "id": "n301_oral_midweek",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["чеклист"],
            "decisions": [{"must_include": ["чеклист"]}],
            "action_items": [
                {
                    "must_include": ["тикет"],
                    "owner": "Саша",
                    "deadline_must_include": ["2026-12-09"],
                    "optional": True,
                },
                {
                    "must_include": ["сводк"],
                    "owners_any": ["Олег", "Ира"],
                },
            ],
        },
        notes="PROBE-v3 sealed: fillers, self-correct pair, addressed imperative (1,20,32).",
    )

    add(
        "n302_self_correct_weekday",
        participants=[{"name": "Вика"}, {"name": "Глеб"}],
        transcript="""
[2026-12-06T10:00:00Z] Вика: Тема — патч.
[2026-12-06T10:01:00Z] Вика: Решили выкатить патч.
[2026-12-06T10:02:00Z] Глеб: Я… ну… сделаю патч к понедельнику… нет, во вторник.
[2026-12-06T10:03:00Z] Вика: Срок — ну, скажем, послезавтра вечером для ревью.
""",
        expected={
            "id": "n302_self_correct_weekday",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["патч"],
            "decisions": [{"must_include": ["патч"]}],
            "action_items": [
                {
                    "must_include": ["патч"],
                    "owner": "Глеб",
                    "deadline_must_include": ["2026-12-08"],
                },
                {
                    "must_include": ["ревью"],
                    "owner": "Вика",
                    "deadline_must_include": ["2026-12-08"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v3: unfinished + weekday self-correct + послезавтра (2,3,29).",
    )

    add(
        "n303_en_eod_ask",
        participants=[{"name": "Tess"}, {"name": "Nikita"}, {"name": "Mara"}],
        transcript="""
[2026-12-06T11:00:00Z] Tess: Topic — metrics.
[2026-12-06T11:01:00Z] Tess: We decided to pull metrics.
[2026-12-06T11:02:00Z] Tess: I'll grab the metrics dump — EOD tomorrow.
[2026-12-06T11:03:00Z] Mara: Have Nikita write the RFC no later than the 18th.
[2026-12-06T11:04:00Z] Tess: Can someone from QA poke the build?
""",
        expected={
            "id": "n303_en_eod_ask",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["metric"],
            "decisions": [{"must_include": ["metric"]}],
            "action_items": [
                {
                    "must_include": ["metric"],
                    "owner": "Tess",
                    "deadline_must_include": ["2026-12-07"],
                },
                {
                    "must_include": ["RFC"],
                    "owner": "Nikita",
                    "deadline_must_include": ["2026-12-18"],
                },
                {"must_include": ["build"], "owner": None, "optional": True},
            ],
        },
        notes="PROBE-v3 EN: I'll grab, have X, can someone, EOD tomorrow, 18th (7,8,23,24,25).",
    )

    add(
        "n304_event_before_after",
        participants=[{"name": "Лена"}, {"name": "Рома"}],
        transcript="""
[2026-12-06T12:00:00Z] Лена: Тема — демо.
[2026-12-06T12:01:00Z] Лена: Решили идти на демо.
[2026-12-06T12:02:00Z] Лена: Мы вдвоём с Ромой допилим слайды перед созвоном с клиентом.
[2026-12-06T12:03:00Z] Рома: After Q&A I'll polish notes.
""",
        expected={
            "id": "n304_event_before_after",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["демо"],
            "decisions": [{"must_include": ["демо"]}],
            "action_items": [
                {
                    "must_include": ["слайд"],
                    "owners_any": ["Лена", "Рома"],
                    "deadline_must_include": ["before:"],
                    "optional": True,
                },
                {
                    "must_include": ["note"],
                    "owner": "Рома",
                    "deadline_must_include": ["after:"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v3: pair we, before call, after Q&A (9,10,26).",
    )

    add(
        "n305_range_delegate",
        participants=[{"name": "Максим"}, {"name": "Кирилл"}, {"name": "Вика"}],
        transcript="""
[2026-12-06T13:00:00Z] Кирилл: Тема — выгрузка.
[2026-12-06T13:01:00Z] Кирилл: Решили сделать выгрузку.
[2026-12-06T13:02:00Z] Кирилл: Делегируем это Вике — окно с девятого по одиннадцатое.
[2026-12-06T13:03:00Z] Кирилл: Пусть… эээ… Максим, да — глянет логи к обеду в четверг.
""",
        expected={
            "id": "n305_range_delegate",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["выгруз"],
            "decisions": [{"must_include": ["выгруз"]}],
            "action_items": [
                {
                    "must_include": ["выгруз"],
                    "owner": "Вика",
                    "deadline_must_include": ["2026-12-11"],
                    "optional": True,
                },
                {
                    "must_include": ["лог"],
                    "owner": "Максим",
                    "deadline_must_include": ["2026-12-10"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v3: delegate, oral пусть, range, до обеда (4,11,21,27).",
    )

    add(
        "n306_january_duty",
        participants=[{"name": "Нора"}, {"name": "Пётр"}],
        transcript="""
[2026-12-06T14:00:00Z] Нора: Тема — план января.
[2026-12-06T14:01:00Z] Нора: Решили сдвинуть старт.
[2026-12-06T14:02:00Z] Пётр: Бюджет — примерно середина января.
[2026-12-06T14:03:00Z] Нора: Разберётся поддержка — в течение суток.
[2026-12-06T14:04:00Z] Пётр: Ответственный — отдел продаж, короче.
""",
        expected={
            "id": "n306_january_duty",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["январ"],
            "decisions": [{"must_include": ["старт"]}],
            "action_items": [
                {
                    "must_include": ["бюджет"],
                    "owner": "Пётр",
                    "deadline_must_include": ["2027-01"],
                    "optional": True,
                },
                {"must_include": ["сутк"], "owner": None, "optional": True},
            ],
            "forbidden_owners": ["поддержка", "отдел", "продаж"],
        },
        notes="PROBE-v3: mid-January, indefinite support/sales (6,21,22,28).",
    )

    add(
        "n307_cob_friday_two_weeks",
        participants=[{"name": "Dana"}, {"name": "Omar"}],
        transcript="""
[2026-12-06T15:00:00Z] Dana: Topic — freeze.
[2026-12-06T15:01:00Z] Dana: We decided to freeze the branch.
[2026-12-06T15:02:00Z] Omar: I'll prepare the checklist — COB Friday is hard stop.
[2026-12-06T15:03:00Z] Dana: Status note на той неделе что после следующей… короче через две.
""",
        expected={
            "id": "n307_cob_friday_two_weeks",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["freeze"],
            "decisions": [{"must_include": ["freeze"]}],
            "action_items": [
                {
                    "must_include": ["checklist"],
                    "owner": "Omar",
                    "deadline_must_include": ["2026-12-11"],
                },
                {
                    "must_include": ["status"],
                    "owner": "Dana",
                    "deadline_must_include": ["2026-12-20"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v3: COB Friday, oral two-weeks (12,13).",
    )

    add(
        "n308_legal_end_week",
        participants=[{"name": "Юля"}, {"name": "Федя"}],
        transcript="""
[2026-12-06T16:00:00Z] Юля: Тема — договор.
[2026-12-06T16:01:00Z] Юля: Решили дождаться апрува.
[2026-12-06T16:02:00Z] Федя: Я обновлю текст когда юридический апрувнет.
[2026-12-06T16:03:00Z] Юля: Сводку — к концу этой недели.
""",
        expected={
            "id": "n308_legal_end_week",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["договор"],
            "decisions": [{"must_include": ["апрув"]}],
            "action_items": [
                {
                    "must_include": ["текст"],
                    "owner": "Федя",
                    "deadline_must_include": ["after:"],
                    "optional": True,
                },
                {
                    "must_include": ["сводк"],
                    "owner": "Юля",
                    "deadline_must_include": ["2026-12-1"],
                },
            ],
        },
        notes="PROBE-v3: when legal signs, end of this week (14,16).",
    )

    add(
        "n309_three_days_duty",
        participants=[{"name": "Аня"}, {"name": "Боря"}],
        transcript="""
[2026-12-06T17:00:00Z] Аня: Тема — инцидент.
[2026-12-06T17:01:00Z] Аня: Решили закрыть инцидент.
[2026-12-06T17:02:00Z] Боря: Отправлю отчёт через дня три, короче.
[2026-12-06T17:03:00Z] Аня: Подхватит дежурный, кто там сегодня.
""",
        expected={
            "id": "n309_three_days_duty",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["инцидент"],
            "decisions": [{"must_include": ["инцидент"]}],
            "action_items": [
                {
                    "must_include": ["отчёт"],
                    "owner": "Боря",
                    "deadline_must_include": ["2026-12-09"],
                },
                {"must_include": ["дежур"], "owner": None, "optional": True},
            ],
            "forbidden_owners": ["дежурный"],
        },
        notes="PROBE-v3: через дня три, duty indefinite (5,31).",
    )

    add(
        "n310_design_ask_fp",
        participants=[{"name": "Helen"}, {"name": "Mark"}],
        transcript="""
[2026-12-06T18:00:00Z] Helen: Topic — mockups.
[2026-12-06T18:01:00Z] Helen: We decided to refresh mocks.
[2026-12-06T18:02:00Z] Mark: Ask design to refresh the mock by kickoff Monday.
[2026-12-06T18:03:00Z] Helen: В шутку: перепишем всё на Rust к пятнице.
""",
        expected={
            "id": "n310_design_ask_fp",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["mock"],
            "decisions": [{"must_include": ["mock"]}],
            "action_items": [
                {
                    "must_include": ["mock"],
                    "owner": None,
                    "deadline_must_include": ["2026-12-07"],
                    "optional": True,
                }
            ],
            "forbidden_facts": ["Rust", "перепишем"],
        },
        notes="PROBE-v3: ask design + joke FP control (18,30,34).",
    )

    add(
        "n311_hedge_control",
        participants=[{"name": "Ира"}, {"name": "Саша"}],
        transcript="""
[2026-12-06T19:00:00Z] Ира: Тема — фантазии.
[2026-12-06T19:01:00Z] Ира: Если бы мир был идеальным, я бы завтра купил сервер на Марсе.
[2026-12-06T19:02:00Z] Саша: Вроде решили… или нет?
[2026-12-06T19:03:00Z] Ира: Решили пока ничего не менять.
""",
        expected={
            "id": "n311_hedge_control",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["фантаз"],
            "decisions": [{"must_include": ["не менять"], "optional": True}],
            "action_items": [],
            "forbidden_facts": ["Марс", "сервер"],
        },
        notes="PROBE-v3 control: hypothetical + weak decide (33,35).",
    )

    add(
        "n312_twenties_firsts",
        participants=[{"name": "Лёша"}, {"name": "Ника"}],
        transcript="""
[2026-12-06T20:00:00Z] Лёша: Тема — календарь.
[2026-12-06T20:01:00Z] Лёша: Решили зафиксировать даты.
[2026-12-06T20:02:00Z] Ника: Оценку сделаю в двадцатых числах.
[2026-12-06T20:03:00Z] Лёша: План — в первых числах.
""",
        expected={
            "id": "n312_twenties_firsts",
            "split": "probe",
            "difficulty": "hard",
            "style": "probe_v3",
            "topic_must_include": ["календар"],
            "decisions": [{"must_include": ["дат"]}],
            "action_items": [
                {
                    "must_include": ["оценк"],
                    "owner": "Ника",
                    "deadline_must_include": ["2026-12-20"],
                    "optional": True,
                },
                {
                    "must_include": ["план"],
                    "owner": "Лёша",
                    "deadline_must_include": ["2027-01"],
                    "optional": True,
                },
            ],
        },
        notes="PROBE-v3: twenties / first days of month (17).",
    )
    return ids


def remap_roles() -> None:
    for path in sorted(GOLDEN.glob("*/expected.protocol.json")):
        case_id = path.parent.name
        data = json.loads(path.read_text(encoding="utf-8"))
        if case_id.startswith("n3"):
            data["split"] = "probe"
            data["role"] = "probe"
            data.pop("frozen", None)
        elif case_id.startswith("np"):
            # Burned probe-v2 → hard-dev for regression.
            data["split"] = "dev"
            data["role"] = "dev"
            data["difficulty"] = "hard"
            data["burned_probe"] = "v2"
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
        "version": 7,
        "count": len(cases),
        "privacy": "synthetic-only",
        "roles": {
            "dev": "tuning (includes burned probe-v2 np*)",
            "validation": "threshold & CI floors (pp*)",
            "test": "frozen until release (ho*)",
            "probe": "blind anti-overfit probe-v3 (n3*); measure once",
        },
        "splits": splits,
        "cases": cases,
    }
    (GOLDEN / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    ids = seed_probe_v3()
    remap_roles()
    rebuild_manifest()
    print("probe_v3:", ", ".join(ids))


if __name__ == "__main__":
    main()
