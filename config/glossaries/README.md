# RU meeting jargon packs (opt-in)

Не подключены к product default. См. `docs/design/jargon-sets-ru.md`.

```bash
jazz-scribe live ... --asr-glossary-file config/glossaries/manifest.toml
jazz-scribe live ... --asr-glossary-file config/glossaries/manifest.toml --asr-glossary-fuzzy

# Local candidate mining (no network):
jazz-scribe glossary suggest path/to/meetings --format text
```

FP/ROC: `scripts/measure_glossary_fp_and_fuzzy_roc.py` → `docs/verification/jargon-fp-2026-12-06/`.
