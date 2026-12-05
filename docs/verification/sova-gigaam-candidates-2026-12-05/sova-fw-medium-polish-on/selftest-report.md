# Selftest report (offline)

- Started: 2026-12-05T18:51:48Z
- Ended: 2026-12-05T18:55:00Z
- Corpus: `sova_rudevices`
- ASR: `faster_whisper` / profile `balanced`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.352014 |
| CER | 0.280584 |
| attribution_accuracy | 0.8375 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.999969 |
| latency_to_final_ms p50/p95 | 2192.9 / 3216.86 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- wer>0.35 (got 0.3520)
- cer>0.2 (got 0.2806)
- attribution_accuracy<0.95 (got 0.8375)

## Utterances

- `sova_test_00011` WER=0.25 CER=0.05263157894736842 aligned=True attr=True
- `sova_test_00049` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00074` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00079` WER=0.1111111111111111 CER=0.06896551724137931 aligned=True attr=True
- `sova_test_00095` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00113` WER=0.14285714285714285 CER=0.05 aligned=True attr=True
- `sova_test_00129` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00251` WER=0.42857142857142855 CER=0.40476190476190477 aligned=True attr=True
- `sova_test_00288` WER=0.07142857142857142 CER=0.015384615384615385 aligned=True attr=True
- `sova_test_00349` WER=0.2 CER=0.05 aligned=True attr=True
- `sova_test_00375` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00451` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00454` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00476` WER=0.2 CER=0.06521739130434782 aligned=True attr=True
- `sova_test_00480` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00493` WER=0.25 CER=0.2 aligned=True attr=True
- `sova_test_00525` WER=0.7142857142857143 CER=0.7058823529411765 aligned=True attr=True
- `sova_test_00563` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00668` WER=0.2 CER=0.14925373134328357 aligned=True attr=True
- `sova_test_00671` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00705` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00783` WER=0.14285714285714285 CER=0.06060606060606061 aligned=True attr=True
- `sova_test_00917` WER=0.5714285714285714 CER=0.4230769230769231 aligned=True attr=True
- `sova_test_00938` WER=0.5 CER=0.35714285714285715 aligned=True attr=True
- `sova_test_00945` WER=0.4 CER=0.05714285714285714 aligned=True attr=True
- `sova_test_00950` WER=0.4444444444444444 CER=0.3 aligned=True attr=True
- `sova_test_00953` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00986` WER=0.25 CER=0.11764705882352941 aligned=True attr=True
- `sova_test_01032` WER=0.0625 CER=0.05405405405405406 aligned=True attr=True
- `sova_test_01037` WER=0.06666666666666667 CER=0.016666666666666666 aligned=True attr=True
- `sova_test_01099` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01120` WER=0.6875 CER=0.3953488372093023 aligned=True attr=True
- `sova_test_01149` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01187` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01303` WER=0.3333333333333333 CER=0.21428571428571427 aligned=True attr=True
- `sova_test_01361` WER=0.7142857142857143 CER=0.2619047619047619 aligned=True attr=True
- `sova_test_01395` WER=0.25 CER=0.1 aligned=True attr=True
- `sova_test_01402` WER=0.5714285714285714 CER=0.3333333333333333 aligned=True attr=True
- `sova_test_01581` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01587` WER=0.5625 CER=0.4426229508196721 aligned=True attr=True
- `sova_test_01619` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01620` WER=0.3 CER=0.10256410256410256 aligned=True attr=True
- `sova_test_01658` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01667` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01693` WER=0.5714285714285714 CER=0.2857142857142857 aligned=True attr=True
- `sova_test_01750` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01837` WER=0.42857142857142855 CER=0.23684210526315788 aligned=True attr=True
- `sova_test_01886` WER=0.18181818181818182 CER=0.07547169811320754 aligned=True attr=True
- `sova_test_01929` WER=0.6666666666666666 CER=0.1 aligned=True attr=True
- `sova_test_01941` WER=0.16666666666666666 CER=0.18 aligned=True attr=True
- `sova_test_01987` WER=0.5 CER=0.4782608695652174 aligned=True attr=True
- `sova_test_02018` WER=0.4 CER=0.0625 aligned=True attr=True
- `sova_test_02019` WER=0.1111111111111111 CER=0.022727272727272728 aligned=True attr=True
- `sova_test_02065` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02133` WER=0.14285714285714285 CER=0.06666666666666667 aligned=True attr=True
- `sova_test_02165` WER=0.6666666666666666 CER=0.6984126984126984 aligned=True attr=True
- `sova_test_02168` WER=0.42857142857142855 CER=0.3055555555555556 aligned=True attr=True
- `sova_test_02195` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02220` WER=0.6666666666666666 CER=0.08 aligned=True attr=True
- `sova_test_02251` WER=0.25 CER=0.0851063829787234 aligned=True attr=True
- `sova_test_02301` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02336` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02385` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02424` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02483` WER=0.2857142857142857 CER=0.06060606060606061 aligned=True attr=True
- `sova_test_02523` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02536` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02560` WER=0.14285714285714285 CER=0.05128205128205128 aligned=True attr=True
- `sova_test_02594` WER=0.75 CER=0.7647058823529411 aligned=True attr=True
- `sova_test_02603` WER=0.5 CER=0.3333333333333333 aligned=True attr=True
- `sova_test_02604` WER=0.5 CER=0.5238095238095238 aligned=True attr=True
- `sova_test_02653` WER=0.6666666666666666 CER=0.2916666666666667 aligned=True attr=True
- `sova_test_02736` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02753` WER=0.5 CER=0.5 aligned=True attr=True
- `sova_test_02794` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02807` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02831` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02840` WER=0.25 CER=0.03333333333333333 aligned=True attr=True
