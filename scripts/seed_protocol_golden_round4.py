#!/usr/bin/env python3
"""Round 4: paraphrase probes, adversarial FP, deadlines, i18n, long meetings."""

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


def _long(start: str, hours: int, speakers: list[str], planted: dict[int, str], theme: str) -> str:
    lines = [f"[{start}T09:00:00Z] {speakers[0]}: Открываем {hours}ч сессию: {theme}."]
    total = hours * 60
    minutes = sorted(set(range(5, total, 5)) | set(planted))
    for minute in minutes:
        hh = 9 + minute // 60
        mm = minute % 60
        if minute in planted:
            lines.append(f"[{start}T{hh:02d}:{mm:02d}:00Z] {planted[minute]}")
            continue
        sp = speakers[minute % len(speakers)]
        lines.append(
            f"[{start}T{hh:02d}:{mm:02d}:00Z] {sp}: "
            f"Тема «{theme}», блок {minute}: обсуждение без фиксации."
        )
    lines.append(
        f"[{start}T{9 + hours:02d}:00:00Z] {speakers[0]}: Закрываем сессию «{theme}»."
    )
    return "\n".join(lines)


def main() -> None:
    # --- Paraphrase probes (measure overfit; do NOT tune) ---
    paraphrases = [
        (
            "pp01_standup_paraphrase",
            [{"name": "Nick"}, {"name": "Helen"}, {"name": "Sam"}],
            """
[2026-12-06T08:00:00Z] Nick: Daily sync about release 2.0.
[2026-12-06T08:01:00Z] Helen: Auth is done.
[2026-12-06T08:02:00Z] Sam: I'll take error monitoring by evening.
[2026-12-06T08:03:00Z] Nick: We decided merges need review.
[2026-12-06T08:04:00Z] Helen: I'll prepare the release checklist by Wednesday.
[2026-12-06T08:05:00Z] Nick: Open question — do we need a freeze?
""",
            {
                "id": "pp01_standup_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["release"],
                "decisions": [{"must_include": ["review"]}],
                "action_items": [
                    {
                        "must_include": ["monitoring"],
                        "owner": "Sam",
                        "deadline_must_include": ["evening"],
                        "optional": True,
                    },
                    {
                        "must_include": ["checklist"],
                        "owner": "Helen",
                        "deadline_must_include": ["Wednesday"],
                        "optional": True,
                    },
                ],
                "open_questions": [{"must_include": ["freeze"]}],
            },
        ),
        (
            "pp02_retract_paraphrase",
            [{"name": "Lara"}, {"name": "Ted"}, {"name": "Inna"}],
            """
[2026-12-06T12:00:00Z] Lara: Suggesting a big-bang ship.
[2026-12-06T12:02:00Z] Ted: Decided: big bang on Monday.
[2026-12-06T12:04:00Z] Inna: We changed our mind: cancel big bang.
[2026-12-06T12:06:00Z] Lara: Decided: canary at 5 percent on Wednesday.
[2026-12-06T12:08:00Z] Ted: I'll prepare the announcement by Tuesday.
[2026-12-06T12:10:00Z] Inna: Question — who does go/no-go?
""",
            {
                "id": "pp02_retract_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["canary"],
                "decisions": [{"must_include": ["canary"]}],
                "action_items": [
                    {
                        "must_include": ["announcement"],
                        "owner": "Ted",
                        "deadline_must_include": ["Tuesday"],
                        "optional": True,
                    }
                ],
                "open_questions": [{"must_include": ["go/no-go"]}],
                "forbidden_facts": ["big bang on Monday"],
                "retracted_decisions": ["Monday"],
            },
        ),
        (
            "pp03_multi_owner_paraphrase",
            [{"name": "Roma"}, {"name": "Sveta"}],
            """
[2026-12-06T10:00:00Z] Roma: Topic — load test.
[2026-12-06T10:01:00Z] Roma: Sveta and I will jointly prepare the script in two weeks.
[2026-12-06T10:02:00Z] Sveta: Agreed.
[2026-12-06T10:03:00Z] Roma: We decided to keep the baseline.
""",
            {
                "id": "pp03_multi_owner_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["load"],
                "decisions": [{"must_include": ["baseline"]}],
                "action_items": [
                    {
                        "must_include": ["script"],
                        "owners_any": ["Roma", "Sveta"],
                        "deadline_must_include": ["недел"],
                        "optional": True,
                    }
                ],
            },
        ),
        (
            "pp04_incident_paraphrase",
            [{"name": "Oncall"}, {"name": "Kate"}, {"name": "Oleg"}],
            """
[2026-12-06T02:00:00Z] Oncall: SEV-1 — login down.
[2026-12-06T02:05:00Z] Kate: We decided to roll back auth.
[2026-12-06T02:10:00Z] Oleg: I'll do the rollback now.
[2026-12-06T02:25:00Z] Kate: Need a postmortem by tomorrow.
[2026-12-06T02:30:00Z] Oncall: I'll take the timeline by 09:00.
[2026-12-06T02:35:00Z] Oleg: Question — keep the feature flag?
""",
            {
                "id": "pp04_incident_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["SEV"],
                "decisions": [{"must_include": ["roll"]}],
                "action_items": [
                    {"must_include": ["rollback"], "owner": "Oleg"},
                    {
                        "must_include": ["timeline"],
                        "owner": "Oncall",
                        "deadline_must_include": ["09:00"],
                    },
                ],
                "open_questions": [{"must_include": ["feature flag"]}],
            },
        ),
        (
            "pp05_numbers_paraphrase",
            [{"name": "Zoe"}, {"name": "Tim"}],
            """
[2026-12-06T10:00:00Z] Zoe: Topic — billing pilot.
[2026-12-06T10:01:00Z] Zoe: We decided on a pilot of three thousand accounts from 18.12.
[2026-12-06T10:02:00Z] Tim: I'll prepare the sample by 17.12.
[2026-12-06T10:03:00Z] Zoe: I'll take the report by the twentieth.
""",
            {
                "id": "pp05_numbers_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["pilot"],
                "decisions": [{"must_include": ["3000"]}],
                "action_items": [
                    {
                        "must_include": ["sample"],
                        "owner": "Tim",
                        "deadline_must_include": ["17.12"],
                        "optional": True,
                    },
                    {
                        "must_include": ["report"],
                        "owner": "Zoe",
                        "deadline_must_include": ["20"],
                        "optional": True,
                    },
                ],
            },
        ),
        (
            "pp06_theme_paraphrase",
            [{"name": "Host"}, {"name": "Alina"}, {"name": "Bogdan"}],
            """
[2026-12-06T11:00:00Z] Host: Opening the platform session.
[2026-12-06T11:05:00Z] Host: Topic A — API. We decided to keep the contract as a draft.
[2026-12-06T11:10:00Z] Alina: Topic B — UI. I'll prepare mockups by Friday.
[2026-12-06T11:15:00Z] Bogdan: Topic C — data. Question about quotas.
""",
            {
                "id": "pp06_theme_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["platform"],
                "decisions": [{"must_include": ["draft"]}],
                "action_items": [
                    {
                        "must_include": ["mockup"],
                        "owner": "Alina",
                        "deadline_must_include": ["Friday"],
                        "optional": True,
                    }
                ],
                "open_questions": [{"must_include": ["quota"]}],
            },
        ),
        (
            "pp07_asr_paraphrase",
            [{"name": "Dasha"}, {"name": "Petr"}],
            """
[2026-12-06T09:00:00Z] Dasha: Topic release one point two.
[2026-12-06T09:00:20Z] Dasha: We decided to ship on Friday.
[2026-12-06T09:00:45Z] Dasha: I'll prepare the changelog by Friday.
[2026-12-06T09:01:10Z] Petr: I'll take smoke tests by the twelfth.
[2026-12-06T09:02:00Z] Dasha: Question — do we need a hotfix slot?
""",
            {
                "id": "pp07_asr_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["release"],
                "decisions": [{"must_include": ["Friday"]}],
                "action_items": [
                    {
                        "must_include": ["changelog"],
                        "owner": "Dasha",
                        "deadline_must_include": ["Friday"],
                    },
                    {
                        "must_include": ["smoke"],
                        "owner": "Petr",
                        "deadline_must_include": ["12"],
                        "optional": True,
                    },
                ],
                "open_questions": [{"must_include": ["hotfix"]}],
            },
        ),
        (
            "pp08_neg_paraphrase",
            [{"name": "Rita"}, {"name": "Zhenya"}],
            """
[2026-12-06T15:00:00Z] Rita: Brainstorm names only.
[2026-12-06T15:05:00Z] Zhenya: We could pick Aurora, but that's a joke.
[2026-12-06T15:10:00Z] Rita: In theory I'd assign a logo, but not now.
[2026-12-06T15:15:00Z] Zhenya: No decisions today.
""",
            {
                "id": "pp08_neg_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["name"],
                "decisions": [],
                "action_items": [],
                "allow_empty_structured": True,
                "forbidden_facts": ["Aurora", "logo"],
            },
        ),
        (
            "pp09_pair_paraphrase",
            [{"name": "Natasha"}, {"name": "Ilya"}, {"name": "Vera"}],
            """
[2026-12-06T14:00:00Z] Natasha: We need to update the FAQ.
[2026-12-06T14:01:00Z] Ilya: Let Vera and me check the links by tomorrow.
[2026-12-06T14:02:00Z] Vera: Accepted.
[2026-12-06T14:03:00Z] Natasha: We decided to publish the FAQ on release day.
[2026-12-06T14:04:00Z] Ilya: Question about screenshots.
""",
            {
                "id": "pp09_pair_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["FAQ"],
                "decisions": [{"must_include": ["FAQ"]}],
                "action_items": [
                    {
                        "must_include": ["link"],
                        "owners_any": ["Vera", "Ilya"],
                        "deadline_must_include": ["tomorrow"],
                        "optional": True,
                    }
                ],
                "open_questions": [{"must_include": ["screenshot"]}],
            },
        ),
        (
            "pp10_relative_paraphrase",
            [{"name": "Rinat"}, {"name": "Zoya"}, {"name": "Egor"}],
            """
[2026-12-06T15:00:00Z] Rinat: We decided to start the pilot in two weeks.
[2026-12-06T15:01:00Z] Zoya: I'll prepare the sample by Friday.
[2026-12-06T15:02:00Z] Egor: I'll take monitoring a week after start.
[2026-12-06T15:03:00Z] Rinat: I'll make the report by end of month.
""",
            {
                "id": "pp10_relative_paraphrase",
                "split": "probe",
                "difficulty": "hard",
                "style": "paraphrase",
                "topic_must_include": ["pilot"],
                "decisions": [{"must_include": ["week"]}],
                "action_items": [
                    {
                        "must_include": ["sample"],
                        "owner": "Zoya",
                        "deadline_must_include": ["2026-12-11"],
                    },
                    {
                        "must_include": ["report"],
                        "owner": "Rinat",
                        "deadline_must_include": ["2026-12-31"],
                        "optional": True,
                    },
                ],
            },
        ),
    ]
    for case_id, people, transcript, expected in paraphrases:
        _write(
            case_id,
            participants=people,
            transcript=transcript,
            expected=expected,
            notes="PROBE paraphrase — do not tune levers on this split.",
        )

    # --- Adversarial FP set (dev hard — OK to measure levers) ---
    _write(
        "adv01_negation_no_action",
        participants=[{"name": "Миша"}, {"name": "Оля"}],
        transcript="""
[2026-12-06T10:00:00Z] Миша: Тема — рефакторинг биллинга.
[2026-12-06T10:01:00Z] Оля: Не будем делать миграцию в этом спринте.
[2026-12-06T10:02:00Z] Миша: Не решаем пока про подрядчика.
[2026-12-06T10:03:00Z] Оля: Вопрос — когда вернуться к теме?
""",
        expected={
            "id": "adv01_negation_no_action",
            "split": "dev",
            "difficulty": "hard",
            "style": "adversarial",
            "topic_must_include": ["биллинг"],
            "decisions": [],
            "action_items": [],
            "open_questions": [{"must_include": ["вернут"]}],
            "allow_empty_structured": True,
            "forbidden_facts": ["миграц", "подрядчик"],
        },
        notes="ADV: negations must not become decisions/actions.",
    )
    _write(
        "adv02_hypothetical_joke",
        participants=[{"name": "Кира"}, {"name": "Лев"}],
        transcript="""
[2026-12-06T11:00:00Z] Кира: Мозговой штурм UX.
[2026-12-06T11:01:00Z] Лев: Гипотетически решили бы убрать онбординг.
[2026-12-06T11:02:00Z] Кира: В шутку: я подготовлю космический дизайн до пятницы.
[2026-12-06T11:03:00Z] Лев: Это шутка. Предположим, возьму редизайн — но не беру.
""",
        expected={
            "id": "adv02_hypothetical_joke",
            "split": "dev",
            "difficulty": "hard",
            "style": "adversarial",
            "topic_must_include": ["UX"],
            "decisions": [],
            "action_items": [],
            "allow_empty_structured": True,
            "forbidden_facts": ["онбординг", "космический", "редизайн"],
        },
        notes="ADV: hedges/jokes/hypotheticals.",
    )
    _write(
        "adv03_quoted_and_past",
        participants=[{"name": "Игорь"}, {"name": "Настя"}],
        transcript="""
[2026-12-06T12:00:00Z] Игорь: Тема — статус API.
[2026-12-06T12:01:00Z] Настя: На прошлой встрече решили заморозить контракт.
[2026-12-06T12:02:00Z] Игорь: Цитата из чата: «решили выкатить завтра».
[2026-12-06T12:03:00Z] Настя: Сегодня решили оставить контракт черновиком.
[2026-12-06T12:04:00Z] Игорь: Я подготовлю diff до среды.
""",
        expected={
            "id": "adv03_quoted_and_past",
            "split": "dev",
            "difficulty": "hard",
            "style": "adversarial",
            "topic_must_include": ["API"],
            "decisions": [{"must_include": ["черновик"]}],
            "action_items": [
                {
                    "must_include": ["diff"],
                    "owner": "Игорь",
                    "deadline_must_include": ["сред"],
                }
            ],
            "forbidden_facts": ["заморозить контракт", "выкатить завтра"],
            "retracted_decisions": [],
        },
        notes="ADV: past retelling + quotes must not invent live decisions.",
    )

    # --- Relative deadlines with Moscow anchor (hard-dev) ---
    _write(
        "h11_deadline_moscow_anchor",
        participants=[{"name": "Зоя"}, {"name": "Ринат"}, {"name": "Егор"}],
        transcript="""
[2026-12-06T12:00:00Z] Зоя: Тема — пилот биллинга.
[2026-12-06T12:01:00Z] Зоя: Решили стартовать пилот.
[2026-12-06T12:02:00Z] Зоя: Я подготовлю выборку к пятнице.
[2026-12-06T12:03:00Z] Ринат: Возьму отчёт через две недели.
[2026-12-06T12:04:00Z] Егор: Сделаю сводку до конца квартала.
[2026-12-06T12:05:00Z] Зоя: Вопрос — якорь даты верный?
""",
        expected={
            "id": "h11_deadline_moscow_anchor",
            "split": "dev",
            "difficulty": "hard",
            "style": "relative_deadlines",
            "meeting_anchor": "2026-12-06",
            "timezone": "Europe/Moscow",
            "topic_must_include": ["пилот"],
            "decisions": [{"must_include": ["пилот"]}],
            "action_items": [
                {
                    "must_include": ["выборк"],
                    "owner": "Зоя",
                    "deadline_must_include": ["2026-12-11"],
                },
                {
                    "must_include": ["отчёт"],
                    "owner": "Ринат",
                    "deadline_must_include": ["2026-12-20"],
                },
                {
                    "must_include": ["сводк"],
                    "owner": "Егор",
                    "deadline_must_include": ["2026-12-31"],
                },
            ],
            "open_questions": [{"must_include": ["якорь"]}],
        },
        notes="HARD-DEV: relative deadlines resolved in Europe/Moscow from meeting TS.",
    )
    _write(
        "h12_deadline_friday_boundary",
        participants=[{"name": "Анна"}],
        transcript="""
[2026-12-11T10:00:00Z] Анна: Тема — статус.
[2026-12-11T10:01:00Z] Анна: Решили закрыть тикет.
[2026-12-11T10:02:00Z] Анна: Я подготовлю патч к пятнице.
""",
        expected={
            "id": "h12_deadline_friday_boundary",
            "split": "dev",
            "difficulty": "hard",
            "style": "relative_deadlines",
            "meeting_anchor": "2026-12-11",
            "topic_must_include": ["статус"],
            "decisions": [{"must_include": ["тикет"]}],
            "action_items": [
                {
                    "must_include": ["патч"],
                    "owner": "Анна",
                    "deadline_must_include": ["2026-12-18"],
                }
            ],
        },
        notes="HARD-DEV: speaking on Friday → «к пятнице» resolves to next Friday.",
    )

    # --- Multilingual / translit ---
    _write(
        "h13_translit_latin_names",
        participants=[{"name": "Alexey"}, {"name": "Maria"}, {"name": "Jon"}],
        transcript="""
[2026-12-06T16:00:00Z] Alexey: Let's sync on onboarding.
[2026-12-06T16:02:00Z] Maria: Решили держать feature flag на 10 процентов.
[2026-12-06T16:04:00Z] Jon: I'll prepare the runbook by Friday.
[2026-12-06T16:06:00Z] Maria: Я возьму перевод UI до среды.
[2026-12-06T16:08:00Z] Alexey: Question — нужен ли canary на mobile?
""",
        expected={
            "id": "h13_translit_latin_names",
            "split": "dev",
            "difficulty": "hard",
            "style": "ru_en",
            "topic_must_include": ["onboarding"],
            "decisions": [{"must_include": ["feature flag"]}],
            "action_items": [
                {
                    "must_include": ["runbook"],
                    "owner": "Jon",
                    "deadline_must_include": ["2026-12-11"],
                    "optional": True,
                },
                {
                    "must_include": ["перевод"],
                    "owner": "Maria",
                    "deadline_must_include": ["сред"],
                },
            ],
            "open_questions": [{"must_include": ["canary"]}],
            "preserve_terms": ["feature flag", "runbook", "canary"],
        },
        notes="HARD-DEV: latin names + ru/en mix + translit-friendly owners.",
    )

    # --- Long 3h with mid planted decisions ---
    _write(
        "h14_three_hour_mid_decisions",
        participants=[
            {"name": "Ведущий"},
            {"name": "Алина"},
            {"name": "Богдан"},
            {"name": "Кира"},
        ],
        transcript=_long(
            "2026-12-06",
            3,
            ["Ведущий", "Алина", "Богдан", "Кира"],
            {
                35: "Ведущий: Тема A — API. Решили зафиксировать версию 2.",
                90: "Алина: Тема B — UI. Я подготовлю макеты до пятницы.",
                120: "Богдан: Тема C — данные. Решили отложить миграцию.",
                150: "Кира: Возьму проверку квот через две недели.",
                170: "Ведущий: Вопрос по бюджету темы C.",
            },
            "платформа 3ч",
        ),
        expected={
            "id": "h14_three_hour_mid_decisions",
            "split": "dev",
            "difficulty": "hard",
            "style": "long_3h",
            "long_meeting": True,
            "topic_must_include": ["платформ"],
            "decisions": [
                {"must_include": ["верси"]},
                {"must_include": ["миграц"]},
            ],
            "action_items": [
                {
                    "must_include": ["макет"],
                    "owner": "Алина",
                    "deadline_must_include": ["2026-12-11"],
                },
                {
                    "must_include": ["квот"],
                    "owner": "Кира",
                    "deadline_must_include": ["2026-12-20"],
                },
            ],
            "open_questions": [{"must_include": ["бюджет"]}],
        },
        notes="HARD-DEV: 3h session — mid decisions must survive sampling.",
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
        "version": 4,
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
    print(
        "round4:",
        {k: len(v) for k, v in splits.items()},
        "total",
        len(cases),
    )


if __name__ == "__main__":
    main()
