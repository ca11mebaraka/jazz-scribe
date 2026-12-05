# SOVA RuDevices eval subset

Источник: [bond005/sova_rudevices](https://huggingface.co/datasets/bond005/sova_rudevices) (CC BY 4.0).

- `manifest.json` — детерминированная стратифицированная выборка (seed `20261205`, **n=160**, schema 2):
  - **core=80** — исходная короткая выборка (те же id, что n=80 v1);
  - **expansion=80** — strata `numbers` / `fast` / `noisy` / `long` (квоты по 20);
  - поля: id, `row_index`, нормализованный текст, `sha256` WAV, теги; аудио вне git.
  - Дикторы: у RuDevices нет speaker id — разнообразие через spread `row_index`.
- Аудио **не** в git: `jazz-scribe evals fetch-corpus sova` → `$JAZZ_SCRIBE_HOME/corpora/sova_rudevices/audio/`.
- Фикстура refs/tier/tags: `src/jazz_scribe/selftest/fixtures/sova_rudevices.json` (tier **5**).

См. [`docs/verification/sova-rudevices-baseline-ru.md`](../../../docs/verification/sova-rudevices-baseline-ru.md).
