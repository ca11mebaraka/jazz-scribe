# Selftest report (offline)

- Started: 2026-12-05T18:57:59Z
- Ended: 2026-12-05T19:01:49Z
- Corpus: `sova_rudevices`
- ASR: `faster_whisper` / profile `balanced`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.455342 |
| CER | 0.374486 |
| attribution_accuracy | 0.75 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.999969 |
| latency_to_final_ms p50/p95 | 2721.63 / 3840.18 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- wer>0.35 (got 0.4553)
- cer>0.2 (got 0.3745)
- attribution_accuracy<0.95 (got 0.7500)

## Utterances

- `sova_test_00011` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00049` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00074` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00079` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00095` WER=0.5 CER=0.3673469387755102 aligned=True attr=True
- `sova_test_00113` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00129` WER=0.3076923076923077 CER=0.2923076923076923 aligned=True attr=True
- `sova_test_00220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00251` WER=0.5714285714285714 CER=0.40476190476190477 aligned=True attr=True
- `sova_test_00288` WER=0.07142857142857142 CER=0.015384615384615385 aligned=True attr=True
- `sova_test_00349` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00375` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00451` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00454` WER=0.5714285714285714 CER=0.40625 aligned=True attr=True
- `sova_test_00476` WER=0.3 CER=0.15217391304347827 aligned=True attr=True
- `sova_test_00480` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00493` WER=0.5 CER=0.13333333333333333 aligned=True attr=True
- `sova_test_00525` WER=0.42857142857142855 CER=0.35294117647058826 aligned=True attr=True
- `sova_test_00563` WER=0.5294117647058824 CER=0.2463768115942029 aligned=True attr=True
- `sova_test_00668` WER=0.5 CER=0.34328358208955223 aligned=True attr=True
- `sova_test_00671` WER=0.16666666666666666 CER=0.2916666666666667 aligned=True attr=True
- `sova_test_00705` WER=0.13333333333333333 CER=0.10144927536231885 aligned=True attr=True
- `sova_test_00783` WER=0.5714285714285714 CER=0.6060606060606061 aligned=True attr=True
- `sova_test_00917` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00938` WER=0.75 CER=0.5714285714285714 aligned=True attr=True
- `sova_test_00945` WER=0.4 CER=0.05714285714285714 aligned=True attr=True
- `sova_test_00950` WER=0.5555555555555556 CER=0.4 aligned=True attr=True
- `sova_test_00953` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00986` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01032` WER=0.375 CER=0.2972972972972973 aligned=True attr=True
- `sova_test_01037` WER=0.26666666666666666 CER=0.26666666666666666 aligned=True attr=True
- `sova_test_01099` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01120` WER=0.5 CER=0.26744186046511625 aligned=True attr=True
- `sova_test_01149` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01187` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01220` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01303` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01361` WER=0.7142857142857143 CER=0.38095238095238093 aligned=True attr=True
- `sova_test_01395` WER=0.5 CER=0.0 aligned=True attr=True
- `sova_test_01402` WER=0.7142857142857143 CER=1.0833333333333333 aligned=True attr=True
- `sova_test_01581` WER=0.2857142857142857 CER=0.16216216216216217 aligned=True attr=True
- `sova_test_01587` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01619` WER=0.3333333333333333 CER=0.34210526315789475 aligned=True attr=True
- `sova_test_01620` WER=0.2 CER=0.10256410256410256 aligned=True attr=True
- `sova_test_01658` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01667` WER=0.6 CER=0.35 aligned=True attr=True
- `sova_test_01693` WER=0.42857142857142855 CER=0.2 aligned=True attr=True
- `sova_test_01750` WER=0.75 CER=0.4482758620689655 aligned=True attr=True
- `sova_test_01837` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01886` WER=0.45454545454545453 CER=0.3018867924528302 aligned=True attr=True
- `sova_test_01929` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01941` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01987` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02018` WER=0.4 CER=0.0625 aligned=True attr=True
- `sova_test_02019` WER=0.1111111111111111 CER=0.022727272727272728 aligned=True attr=True
- `sova_test_02065` WER=0.5 CER=0.3333333333333333 aligned=True attr=True
- `sova_test_02133` WER=0.14285714285714285 CER=0.06666666666666667 aligned=True attr=True
- `sova_test_02165` WER=0.16666666666666666 CER=0.1746031746031746 aligned=True attr=True
- `sova_test_02168` WER=0.14285714285714285 CER=0.2222222222222222 aligned=True attr=True
- `sova_test_02195` WER=0.6428571428571429 CER=0.6666666666666666 aligned=True attr=True
- `sova_test_02220` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02251` WER=0.25 CER=0.1276595744680851 aligned=True attr=True
- `sova_test_02301` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02336` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02385` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02424` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02483` WER=0.14285714285714285 CER=0.06060606060606061 aligned=True attr=True
- `sova_test_02523` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02536` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02560` WER=0.2857142857142857 CER=0.20512820512820512 aligned=True attr=True
- `sova_test_02594` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02603` WER=0.5 CER=0.6666666666666666 aligned=True attr=True
- `sova_test_02604` WER=0.75 CER=0.6666666666666666 aligned=True attr=True
- `sova_test_02653` WER=0.6666666666666666 CER=0.125 aligned=True attr=True
- `sova_test_02736` WER=0.6666666666666666 CER=0.5 aligned=True attr=True
- `sova_test_02753` WER=0.25 CER=0.07692307692307693 aligned=True attr=True
- `sova_test_02794` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02807` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02831` WER=0.5454545454545454 CER=0.3695652173913043 aligned=True attr=True
- `sova_test_02840` WER=0.5 CER=0.3333333333333333 aligned=True attr=True
