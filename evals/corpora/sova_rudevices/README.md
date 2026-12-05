# SOVA RuDevices eval subset

Источник: [bond005/sova_rudevices](https://huggingface.co/datasets/bond005/sova_rudevices) (CC BY 4.0).

- `manifest.json` — детерминированная выборка (seed `20261205`, n=80): id, `row_index`, нормализованный текст, `sha256` WAV.
- Аудио **не** в git: `jazz-scribe evals fetch-corpus sova` → `$JAZZ_SCRIBE_HOME/corpora/sova_rudevices/audio/`.
- Фикстура refs/tier/tags: `src/jazz_scribe/selftest/fixtures/sova_rudevices.json` (tier **5**).

См. [`docs/verification/sova-rudevices-baseline-ru.md`](../../../docs/verification/sova-rudevices-baseline-ru.md).
