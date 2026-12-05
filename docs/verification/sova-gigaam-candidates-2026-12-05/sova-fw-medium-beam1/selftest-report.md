# Selftest report (offline)

- Started: 2026-12-05T19:05:28Z
- Ended: 2026-12-05T19:08:51Z
- Corpus: `sova_rudevices`
- ASR: `faster_whisper` / profile `fast`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.562172 |
| CER | 0.507669 |
| attribution_accuracy | 0.5875 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 0.999969 |
| latency_to_final_ms p50/p95 | 1879.08 / 3826.93 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- wer>0.45 (got 0.5622)
- cer>0.28 (got 0.5077)
- attribution_accuracy<0.9 (got 0.5875)

## Utterances

- `sova_test_00011` WER=0.75 CER=0.42105263157894735 aligned=True attr=True
- `sova_test_00049` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00074` WER=0.25 CER=0.058823529411764705 aligned=True attr=True
- `sova_test_00079` WER=0.1111111111111111 CER=0.06896551724137931 aligned=True attr=True
- `sova_test_00095` WER=0.2 CER=0.16326530612244897 aligned=True attr=True
- `sova_test_00113` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00129` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00251` WER=0.42857142857142855 CER=0.40476190476190477 aligned=True attr=True
- `sova_test_00288` WER=0.14285714285714285 CER=0.06153846153846154 aligned=True attr=True
- `sova_test_00349` WER=0.6 CER=0.4 aligned=True attr=True
- `sova_test_00375` WER=0.375 CER=0.15384615384615385 aligned=True attr=True
- `sova_test_00451` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00454` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00476` WER=0.2 CER=0.06521739130434782 aligned=True attr=True
- `sova_test_00480` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00493` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00525` WER=0.5714285714285714 CER=0.5 aligned=True attr=True
- `sova_test_00563` WER=0.6470588235294118 CER=0.6376811594202898 aligned=True attr=True
- `sova_test_00668` WER=0.6 CER=0.44776119402985076 aligned=True attr=True
- `sova_test_00671` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00705` WER=0.26666666666666666 CER=0.14492753623188406 aligned=True attr=True
- `sova_test_00783` WER=0.14285714285714285 CER=0.06060606060606061 aligned=True attr=True
- `sova_test_00917` WER=0.5714285714285714 CER=0.4230769230769231 aligned=True attr=True
- `sova_test_00938` WER=0.5 CER=0.5714285714285714 aligned=True attr=True
- `sova_test_00945` WER=0.6 CER=0.14285714285714285 aligned=True attr=True
- `sova_test_00950` WER=0.6666666666666666 CER=0.4 aligned=True attr=True
- `sova_test_00953` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00986` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01032` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01037` WER=0.4 CER=0.4 aligned=True attr=True
- `sova_test_01099` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01120` WER=0.6875 CER=0.5581395348837209 aligned=True attr=True
- `sova_test_01149` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01187` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01220` WER=0.3333333333333333 CER=0.125 aligned=True attr=True
- `sova_test_01303` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01361` WER=0.7142857142857143 CER=0.6190476190476191 aligned=True attr=True
- `sova_test_01395` WER=0.25 CER=0.1 aligned=True attr=True
- `sova_test_01402` WER=0.5714285714285714 CER=0.5416666666666666 aligned=True attr=True
- `sova_test_01581` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01587` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01619` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01620` WER=0.6 CER=0.46153846153846156 aligned=True attr=True
- `sova_test_01658` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01667` WER=0.6 CER=0.65 aligned=True attr=True
- `sova_test_01693` WER=0.14285714285714285 CER=0.08571428571428572 aligned=True attr=True
- `sova_test_01750` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01837` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01886` WER=0.09090909090909091 CER=0.05660377358490566 aligned=True attr=True
- `sova_test_01929` WER=0.3333333333333333 CER=0.05 aligned=True attr=True
- `sova_test_01941` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01987` WER=0.3 CER=0.17391304347826086 aligned=True attr=True
- `sova_test_02018` WER=0.6 CER=0.3125 aligned=True attr=True
- `sova_test_02019` WER=0.3333333333333333 CER=0.2727272727272727 aligned=True attr=True
- `sova_test_02065` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02133` WER=0.2857142857142857 CER=0.26666666666666666 aligned=True attr=True
- `sova_test_02165` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02168` WER=0.2857142857142857 CER=0.25 aligned=True attr=True
- `sova_test_02195` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02220` WER=0.6666666666666666 CER=0.44 aligned=True attr=True
- `sova_test_02251` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02301` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02336` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02385` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02424` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02483` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02523` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02536` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02560` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02594` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02603` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02604` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02653` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02736` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02753` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02794` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02807` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02831` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02840` WER=1.0 CER=1.0 aligned=False attr=False
