# Glossary offline track

Отдельный текстовый трек (без ASR-движка) для jargon/glossary polish.

| Артефакт | Назначение |
|----------|------------|
| `config/glossaries/eval/replace-pairs.jsonl` | exact replace fixtures |
| `config/glossaries/eval/neutral-ru.txt` | SOVA/Pushkin/golden neutral |
| `asr-term-phrases.jsonl` | n≥60 IT/business phrases for glossary ASR-like bench |
| `scripts/measure_glossary_fp_and_fuzzy_roc.py` | FP per pack + fuzzy ROC |
| `scripts/measure_glossary_term_recall.py` | term recall + synthetic token-ER |
| `scripts/measure_glossary_asr_terms.py` | term-acc + WER vs packs; SOVA gate |
| `docs/verification/jargon-bench-*/` | последние таблицы |
| `docs/verification/glossary-asr-terms-*/` | ASR-like + TTS honesty + SOVA gate |

```bash
python scripts/measure_glossary_term_recall.py
python scripts/measure_glossary_fp_and_fuzzy_roc.py
PYTHONPATH=src python scripts/measure_glossary_asr_terms.py --skip-tts
jazz-scribe glossary explain "эс-эл-эй и ку-эй" --glossary-file config/glossaries/manifest.toml
```

Не меняет product default polish. Opt-in packs / project `glossary.toml` / `--participants`.
