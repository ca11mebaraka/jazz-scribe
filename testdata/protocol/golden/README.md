# Protocol golden set (synthetic)

Синтетические сценарии для оценки качества протокола. **Без реальных записей встреч.**

На каждый кейс:

- `transcript.txt`
- `participants.json`
- `expected.protocol.json`
- `notes.md`

Кейсы: `g01_standup`, `g02_planning`, `g03_long_ru`, `g04_no_decisions`, `g05_unclear_owners`, `g06_anglicisms`, `g07_retro`, `g08_interview`, `g09_incident`, `g10_debate`, `g11_interruptions`, `g12_slips`, `g13_numbers_deadlines`, `g14_implicit_actions`, `g15_asr_noise`, `g16_two_hour`

Локальный scorer: `jazz_scribe.llm.golden_score`.
Jev judge (opt-in): `evals/jev/` + `evals loop --jev`.
