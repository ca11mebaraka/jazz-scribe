# Offline ASR quality candidates (2026-12-05)

Design roadmap: [`docs/design/asr-quality-roadmap-ru.md`](../../design/asr-quality-roadmap-ru.md).

| File | Role |
|------|------|
| `summary.json` | Index of all candidates (WER/RTF/RSS) |
| `fw-*.json` | faster-whisper runs with utterance hyps |
| `gigaam-*.json` | GigaAM / onnx-asr attempts |
| `post-*.json` | Postprocess-only re-scores on medium hyps |

Host: Linux cloud agent, 4 vCPU, CPU-only. Not Windows/3700X acceptance numbers; use for relative ranking.
