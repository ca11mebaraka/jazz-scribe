# Selftest report (offline)

- Started: 2026-12-05T19:08:54Z
- Ended: 2026-12-05T19:11:51Z
- Corpus: `sova_rudevices`
- ASR: `faster_whisper` / profile `balanced`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.430823 |
| CER | 0.340067 |
| attribution_accuracy | 0.775 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.999969 |
| latency_to_final_ms p50/p95 | 2070.67 / 2822.5 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- wer>0.35 (got 0.4308)
- cer>0.2 (got 0.3401)
- attribution_accuracy<0.95 (got 0.7750)

## Utterances

- `sova_test_00011` WER=0.25 CER=0.05263157894736842 aligned=True attr=True
- `sova_test_00049` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00074` WER=0.5 CER=0.11764705882352941 aligned=True attr=True
- `sova_test_00079` WER=0.1111111111111111 CER=0.06896551724137931 aligned=True attr=True
- `sova_test_00095` WER=0.2 CER=0.08163265306122448 aligned=True attr=True
- `sova_test_00113` WER=0.14285714285714285 CER=0.025 aligned=True attr=True
- `sova_test_00129` WER=0.5384615384615384 CER=0.4461538461538462 aligned=True attr=True
- `sova_test_00220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00251` WER=0.7142857142857143 CER=0.5714285714285714 aligned=True attr=True
- `sova_test_00288` WER=0.07142857142857142 CER=0.015384615384615385 aligned=True attr=True
- `sova_test_00349` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00375` WER=0.5 CER=0.2564102564102564 aligned=True attr=True
- `sova_test_00451` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00454` WER=0.7142857142857143 CER=0.375 aligned=True attr=True
- `sova_test_00476` WER=0.2 CER=0.06521739130434782 aligned=True attr=True
- `sova_test_00480` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00493` WER=0.5 CER=0.4 aligned=True attr=True
- `sova_test_00525` WER=0.14285714285714285 CER=0.029411764705882353 aligned=True attr=True
- `sova_test_00563` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00668` WER=0.2 CER=0.14925373134328357 aligned=True attr=True
- `sova_test_00671` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00705` WER=0.26666666666666666 CER=0.13043478260869565 aligned=True attr=True
- `sova_test_00783` WER=0.14285714285714285 CER=0.06060606060606061 aligned=True attr=True
- `sova_test_00917` WER=0.5714285714285714 CER=0.4230769230769231 aligned=True attr=True
- `sova_test_00938` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00945` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00950` WER=0.3333333333333333 CER=0.16666666666666666 aligned=True attr=True
- `sova_test_00953` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00986` WER=0.25 CER=0.11764705882352941 aligned=True attr=True
- `sova_test_01032` WER=0.3125 CER=0.14864864864864866 aligned=True attr=True
- `sova_test_01037` WER=0.06666666666666667 CER=0.016666666666666666 aligned=True attr=True
- `sova_test_01099` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01120` WER=0.4375 CER=0.1744186046511628 aligned=True attr=True
- `sova_test_01149` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01187` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01303` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01361` WER=0.7142857142857143 CER=0.30952380952380953 aligned=True attr=True
- `sova_test_01395` WER=0.25 CER=0.1 aligned=True attr=True
- `sova_test_01402` WER=0.5714285714285714 CER=0.375 aligned=True attr=True
- `sova_test_01581` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01587` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01619` WER=0.4444444444444444 CER=0.39473684210526316 aligned=True attr=True
- `sova_test_01620` WER=0.4 CER=0.1794871794871795 aligned=True attr=True
- `sova_test_01658` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01667` WER=0.4 CER=0.1 aligned=True attr=True
- `sova_test_01693` WER=0.14285714285714285 CER=0.08571428571428572 aligned=True attr=True
- `sova_test_01750` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01837` WER=0.7142857142857143 CER=0.5526315789473685 aligned=True attr=True
- `sova_test_01886` WER=0.09090909090909091 CER=0.1320754716981132 aligned=True attr=True
- `sova_test_01929` WER=0.6666666666666666 CER=0.2 aligned=True attr=True
- `sova_test_01941` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01987` WER=0.2 CER=0.043478260869565216 aligned=True attr=True
- `sova_test_02018` WER=0.6 CER=0.28125 aligned=True attr=True
- `sova_test_02019` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02065` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02133` WER=0.14285714285714285 CER=0.06666666666666667 aligned=True attr=True
- `sova_test_02165` WER=0.4166666666666667 CER=0.2698412698412698 aligned=True attr=True
- `sova_test_02168` WER=0.42857142857142855 CER=0.3611111111111111 aligned=True attr=True
- `sova_test_02195` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02220` WER=0.3333333333333333 CER=0.04 aligned=True attr=True
- `sova_test_02251` WER=0.75 CER=0.8297872340425532 aligned=True attr=True
- `sova_test_02301` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02336` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02385` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02424` WER=0.2 CER=0.15789473684210525 aligned=True attr=True
- `sova_test_02483` WER=0.42857142857142855 CER=0.2727272727272727 aligned=True attr=True
- `sova_test_02523` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02536` WER=0.3333333333333333 CER=0.1875 aligned=True attr=True
- `sova_test_02560` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02594` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02603` WER=0.5 CER=0.3333333333333333 aligned=True attr=True
- `sova_test_02604` WER=0.5 CER=0.14285714285714285 aligned=True attr=True
- `sova_test_02653` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02736` WER=0.3333333333333333 CER=0.2 aligned=True attr=True
- `sova_test_02753` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02794` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02807` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02831` WER=0.5454545454545454 CER=0.43478260869565216 aligned=True attr=True
- `sova_test_02840` WER=0.0 CER=0.0 aligned=True attr=True
