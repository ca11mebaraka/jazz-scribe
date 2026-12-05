# Selftest report (offline)

- Started: 2026-12-05T19:02:30Z
- Ended: 2026-12-05T19:05:26Z
- Corpus: `sova_rudevices`
- ASR: `faster_whisper` / profile `balanced`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.395797 |
| CER | 0.331463 |
| attribution_accuracy | 0.7625 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.999969 |
| latency_to_final_ms p50/p95 | 2043.77 / 2710.56 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- wer>0.35 (got 0.3958)
- cer>0.2 (got 0.3315)
- attribution_accuracy<0.95 (got 0.7625)

## Utterances

- `sova_test_00011` WER=0.25 CER=0.05263157894736842 aligned=True attr=True
- `sova_test_00049` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00074` WER=0.25 CER=0.058823529411764705 aligned=True attr=True
- `sova_test_00079` WER=0.4444444444444444 CER=0.3103448275862069 aligned=True attr=True
- `sova_test_00095` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00113` WER=0.14285714285714285 CER=0.025 aligned=True attr=True
- `sova_test_00129` WER=0.3076923076923077 CER=0.2923076923076923 aligned=True attr=True
- `sova_test_00220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00251` WER=0.42857142857142855 CER=0.40476190476190477 aligned=True attr=True
- `sova_test_00288` WER=0.14285714285714285 CER=0.07692307692307693 aligned=True attr=True
- `sova_test_00349` WER=0.4 CER=0.3 aligned=True attr=True
- `sova_test_00375` WER=0.25 CER=0.07692307692307693 aligned=True attr=True
- `sova_test_00451` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00454` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00476` WER=0.2 CER=0.15217391304347827 aligned=True attr=True
- `sova_test_00480` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00493` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00525` WER=0.14285714285714285 CER=0.029411764705882353 aligned=True attr=True
- `sova_test_00563` WER=0.7058823529411765 CER=0.7536231884057971 aligned=True attr=True
- `sova_test_00668` WER=0.2 CER=0.05970149253731343 aligned=True attr=True
- `sova_test_00671` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00705` WER=0.2 CER=0.11594202898550725 aligned=True attr=True
- `sova_test_00783` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00917` WER=0.7142857142857143 CER=0.5 aligned=True attr=True
- `sova_test_00938` WER=0.75 CER=0.6428571428571429 aligned=True attr=True
- `sova_test_00945` WER=0.4 CER=0.05714285714285714 aligned=True attr=True
- `sova_test_00950` WER=0.6666666666666666 CER=0.6 aligned=True attr=True
- `sova_test_00953` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00986` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01032` WER=0.0625 CER=0.05405405405405406 aligned=True attr=True
- `sova_test_01037` WER=0.2 CER=0.15 aligned=True attr=True
- `sova_test_01099` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01120` WER=0.625 CER=0.5 aligned=True attr=True
- `sova_test_01149` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01187` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01303` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01361` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01395` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01402` WER=0.5714285714285714 CER=0.375 aligned=True attr=True
- `sova_test_01581` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01587` WER=0.6875 CER=0.6229508196721312 aligned=True attr=True
- `sova_test_01619` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01620` WER=0.7 CER=0.6923076923076923 aligned=True attr=True
- `sova_test_01658` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01667` WER=0.4 CER=0.35 aligned=True attr=True
- `sova_test_01693` WER=0.5714285714285714 CER=0.5428571428571428 aligned=True attr=True
- `sova_test_01750` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01837` WER=0.42857142857142855 CER=0.23684210526315788 aligned=True attr=True
- `sova_test_01886` WER=0.2727272727272727 CER=0.11320754716981132 aligned=True attr=True
- `sova_test_01929` WER=0.6666666666666666 CER=0.1 aligned=True attr=True
- `sova_test_01941` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01987` WER=0.3 CER=0.17391304347826086 aligned=True attr=True
- `sova_test_02018` WER=0.4 CER=0.125 aligned=True attr=True
- `sova_test_02019` WER=0.3333333333333333 CER=0.09090909090909091 aligned=True attr=True
- `sova_test_02065` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02133` WER=0.14285714285714285 CER=0.06666666666666667 aligned=True attr=True
- `sova_test_02165` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02168` WER=0.2857142857142857 CER=0.25 aligned=True attr=True
- `sova_test_02195` WER=0.2857142857142857 CER=0.19444444444444445 aligned=True attr=True
- `sova_test_02220` WER=0.6666666666666666 CER=0.28 aligned=True attr=True
- `sova_test_02251` WER=0.3333333333333333 CER=0.1276595744680851 aligned=True attr=True
- `sova_test_02301` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02336` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02385` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02424` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02483` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02523` WER=0.6666666666666666 CER=0.2 aligned=True attr=True
- `sova_test_02536` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02560` WER=0.2857142857142857 CER=0.358974358974359 aligned=True attr=True
- `sova_test_02594` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02603` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02604` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02653` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02736` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02753` WER=0.25 CER=0.038461538461538464 aligned=True attr=True
- `sova_test_02794` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02807` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02831` WER=0.09090909090909091 CER=0.13043478260869565 aligned=True attr=True
- `sova_test_02840` WER=0.0 CER=0.0 aligned=True attr=True
