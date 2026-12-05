# Selftest report (offline)

- Started: 2026-12-05T21:01:05Z
- Ended: 2026-12-05T21:06:22Z
- Corpus: `sova_rudevices`
- ASR: `faster_whisper` / profile `balanced`
- TTS: `fixture`
- Pass: **False**

## Metrics

| Metric | Value |
|--------|-------|
| WER | 0.311885 |
| CER | 0.237018 |
| attribution_accuracy | 0.85625 |
| audio_loss_ratio | 0.0 |
| remote_max_rms | 1.0 |
| latency_to_final_ms p50/p95 | 1925.23 / 2694.3 |
| total_wall_ms | None |
| playlist_audio_ms | None |

## Failed checks

- cer>0.2 (got 0.2370)
- attribution_accuracy<0.95 (got 0.8562)

## Utterances

- `sova_test_00011` WER=0.25 CER=0.05263157894736842 aligned=True attr=True
- `sova_test_00022` WER=0.20833333333333334 CER=0.03409090909090909 aligned=True attr=True
- `sova_test_00048` WER=0.07142857142857142 CER=0.04 aligned=True attr=True
- `sova_test_00049` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00074` WER=0.25 CER=0.058823529411764705 aligned=True attr=True
- `sova_test_00076` WER=0.1 CER=0.03333333333333333 aligned=True attr=True
- `sova_test_00079` WER=0.1111111111111111 CER=0.06896551724137931 aligned=True attr=True
- `sova_test_00084` WER=0.1 CER=0.022222222222222223 aligned=True attr=True
- `sova_test_00095` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00107` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00110` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00113` WER=0.7142857142857143 CER=0.725 aligned=True attr=True
- `sova_test_00129` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00158` WER=0.6 CER=0.3157894736842105 aligned=True attr=True
- `sova_test_00220` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00251` WER=0.42857142857142855 CER=0.40476190476190477 aligned=True attr=True
- `sova_test_00288` WER=0.5714285714285714 CER=0.5846153846153846 aligned=True attr=True
- `sova_test_00323` WER=0.3333333333333333 CER=0.08333333333333333 aligned=True attr=True
- `sova_test_00333` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00349` WER=0.2 CER=0.05 aligned=True attr=True
- `sova_test_00360` WER=0.3333333333333333 CER=0.21052631578947367 aligned=True attr=True
- `sova_test_00375` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00386` WER=0.3 CER=0.2676056338028169 aligned=True attr=True
- `sova_test_00424` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00429` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00451` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00454` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00455` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00459` WER=0.5 CER=0.3269230769230769 aligned=True attr=True
- `sova_test_00460` WER=0.7 CER=0.45454545454545453 aligned=True attr=True
- `sova_test_00476` WER=0.2 CER=0.06521739130434782 aligned=True attr=True
- `sova_test_00478` WER=0.42857142857142855 CER=0.125 aligned=True attr=True
- `sova_test_00480` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00493` WER=0.75 CER=1.2666666666666666 aligned=True attr=True
- `sova_test_00503` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00525` WER=0.5714285714285714 CER=0.4411764705882353 aligned=True attr=True
- `sova_test_00544` WER=0.23076923076923078 CER=0.05813953488372093 aligned=True attr=True
- `sova_test_00563` WER=0.7058823529411765 CER=0.3333333333333333 aligned=True attr=True
- `sova_test_00668` WER=0.1 CER=0.04477611940298507 aligned=True attr=True
- `sova_test_00671` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00689` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00702` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00705` WER=0.13333333333333333 CER=0.07246376811594203 aligned=True attr=True
- `sova_test_00741` WER=0.5 CER=0.18181818181818182 aligned=True attr=True
- `sova_test_00775` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00783` WER=0.14285714285714285 CER=0.06060606060606061 aligned=True attr=True
- `sova_test_00817` WER=0.75 CER=0.6071428571428571 aligned=True attr=True
- `sova_test_00819` WER=0.25 CER=0.044444444444444446 aligned=True attr=True
- `sova_test_00846` WER=0.2222222222222222 CER=0.0 aligned=True attr=True
- `sova_test_00860` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00866` WER=0.5 CER=0.0967741935483871 aligned=True attr=True
- `sova_test_00895` WER=0.1111111111111111 CER=0.0425531914893617 aligned=True attr=True
- `sova_test_00917` WER=0.5714285714285714 CER=0.4230769230769231 aligned=True attr=True
- `sova_test_00938` WER=0.5 CER=0.35714285714285715 aligned=True attr=True
- `sova_test_00945` WER=0.4 CER=0.05714285714285714 aligned=True attr=True
- `sova_test_00950` WER=0.4444444444444444 CER=0.3 aligned=True attr=True
- `sova_test_00953` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_00955` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_00956` WER=0.2777777777777778 CER=0.18518518518518517 aligned=True attr=True
- `sova_test_00986` WER=0.25 CER=0.11764705882352941 aligned=True attr=True
- `sova_test_01032` WER=0.5625 CER=0.6486486486486487 aligned=True attr=True
- `sova_test_01037` WER=0.06666666666666667 CER=0.016666666666666666 aligned=True attr=True
- `sova_test_01099` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01120` WER=0.375 CER=0.16279069767441862 aligned=True attr=True
- `sova_test_01149` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01170` WER=0.5 CER=0.5833333333333334 aligned=True attr=True
- `sova_test_01172` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01187` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01220` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01257` WER=0.07692307692307693 CER=0.012195121951219513 aligned=True attr=True
- `sova_test_01290` WER=0.3333333333333333 CER=0.2 aligned=True attr=True
- `sova_test_01303` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01310` WER=0.1111111111111111 CER=0.021505376344086023 aligned=True attr=True
- `sova_test_01317` WER=0.125 CER=0.02247191011235955 aligned=True attr=True
- `sova_test_01331` WER=0.17647058823529413 CER=0.06329113924050633 aligned=True attr=True
- `sova_test_01361` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01395` WER=0.25 CER=0.1 aligned=True attr=True
- `sova_test_01402` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01403` WER=0.25 CER=0.3333333333333333 aligned=True attr=True
- `sova_test_01406` WER=0.3333333333333333 CER=0.15625 aligned=True attr=True
- `sova_test_01423` WER=0.25 CER=0.11764705882352941 aligned=True attr=True
- `sova_test_01449` WER=0.2 CER=0.058823529411764705 aligned=True attr=True
- `sova_test_01512` WER=0.35714285714285715 CER=0.11267605633802817 aligned=True attr=True
- `sova_test_01540` WER=0.1 CER=0.12 aligned=True attr=True
- `sova_test_01565` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01579` WER=0.23809523809523808 CER=0.023529411764705882 aligned=True attr=True
- `sova_test_01581` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01587` WER=0.5625 CER=0.5081967213114754 aligned=True attr=True
- `sova_test_01597` WER=0.25 CER=0.0625 aligned=True attr=True
- `sova_test_01619` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01620` WER=0.3 CER=0.10256410256410256 aligned=True attr=True
- `sova_test_01658` WER=0.3333333333333333 CER=0.36363636363636365 aligned=True attr=True
- `sova_test_01667` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01680` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01683` WER=0.3333333333333333 CER=0.1111111111111111 aligned=True attr=True
- `sova_test_01693` WER=0.14285714285714285 CER=0.05714285714285714 aligned=True attr=True
- `sova_test_01716` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01729` WER=0.25 CER=0.12903225806451613 aligned=True attr=True
- `sova_test_01750` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01754` WER=0.75 CER=0.574468085106383 aligned=True attr=True
- `sova_test_01837` WER=0.5714285714285714 CER=0.39473684210526316 aligned=True attr=True
- `sova_test_01842` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01843` WER=0.6470588235294118 CER=0.7066666666666667 aligned=True attr=True
- `sova_test_01848` WER=0.09090909090909091 CER=0.015151515151515152 aligned=True attr=True
- `sova_test_01886` WER=0.36363636363636365 CER=0.20754716981132076 aligned=True attr=True
- `sova_test_01896` WER=0.06666666666666667 CER=0.029411764705882353 aligned=True attr=True
- `sova_test_01899` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01929` WER=0.6666666666666666 CER=0.1 aligned=True attr=True
- `sova_test_01941` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_01980` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_01987` WER=0.3 CER=0.13043478260869565 aligned=True attr=True
- `sova_test_02001` WER=0.75 CER=0.2727272727272727 aligned=True attr=True
- `sova_test_02018` WER=0.4 CER=0.0625 aligned=True attr=True
- `sova_test_02019` WER=0.1111111111111111 CER=0.022727272727272728 aligned=True attr=True
- `sova_test_02051` WER=0.3333333333333333 CER=0.058823529411764705 aligned=True attr=True
- `sova_test_02065` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02072` WER=0.125 CER=0.0821917808219178 aligned=True attr=True
- `sova_test_02084` WER=0.18181818181818182 CER=0.08181818181818182 aligned=True attr=True
- `sova_test_02094` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02117` WER=0.5 CER=0.21428571428571427 aligned=True attr=True
- `sova_test_02133` WER=0.14285714285714285 CER=0.06666666666666667 aligned=True attr=True
- `sova_test_02165` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02168` WER=0.2857142857142857 CER=0.25 aligned=True attr=True
- `sova_test_02172` WER=0.26666666666666666 CER=0.2037037037037037 aligned=True attr=True
- `sova_test_02186` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02195` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02220` WER=0.6666666666666666 CER=0.08 aligned=True attr=True
- `sova_test_02251` WER=0.16666666666666666 CER=0.06382978723404255 aligned=True attr=True
- `sova_test_02301` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02309` WER=0.6363636363636364 CER=0.4838709677419355 aligned=True attr=True
- `sova_test_02336` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02385` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02423` WER=0.07692307692307693 CER=0.08333333333333333 aligned=True attr=True
- `sova_test_02424` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02437` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02442` WER=0.4166666666666667 CER=0.2564102564102564 aligned=True attr=True
- `sova_test_02483` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02523` WER=0.6666666666666666 CER=0.2 aligned=True attr=True
- `sova_test_02536` WER=0.6666666666666666 CER=0.4375 aligned=True attr=True
- `sova_test_02541` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02560` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02594` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02603` WER=0.5 CER=0.3333333333333333 aligned=True attr=True
- `sova_test_02604` WER=0.25 CER=0.23809523809523808 aligned=True attr=True
- `sova_test_02619` WER=1.0 CER=1.0 aligned=False attr=False
- `sova_test_02653` WER=0.6666666666666666 CER=0.20833333333333334 aligned=True attr=True
- `sova_test_02704` WER=0.4 CER=0.4 aligned=True attr=True
- `sova_test_02717` WER=0.21052631578947367 CER=0.225 aligned=True attr=True
- `sova_test_02733` WER=0.5 CER=0.047619047619047616 aligned=True attr=True
- `sova_test_02736` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02742` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02751` WER=0.043478260869565216 CER=0.009708737864077669 aligned=True attr=True
- `sova_test_02753` WER=0.25 CER=0.038461538461538464 aligned=True attr=True
- `sova_test_02794` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02807` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02831` WER=0.18181818181818182 CER=0.15217391304347827 aligned=True attr=True
- `sova_test_02840` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02878` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02887` WER=0.0 CER=0.0 aligned=True attr=True
- `sova_test_02898` WER=0.5 CER=0.3888888888888889 aligned=True attr=True
