# Speech-to-text benchmark results

Written by `bench.py report` — don't edit by hand. What the tests are and how they're scored:
[../README.md](../README.md). Word error rate (WER): lower is better.

| Run | Engine and model | Hesper | WER | EN | FR | EN+FR | Other | Names | Longest gap | Speed | Load | Memory | Machine |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [2026-12-22-parakeet](2026-12-22-parakeet/run.json) | NVIDIA Parakeet TDT 0.6B v3, int8 (sherpa-onnx), pieces ≤ 25 s | 0.7.5 (69f39ba) | **5.5 %** | 2.8 % | 5.4 % | 8.2 % | 3.6 % | 72/93 | 16 words | ×15.7 | 2 s | 1.83 GB | Apple M2, 8 GB, macOS 27.0.1 |
| [2026-12-22-parakeet-8s](2026-12-22-parakeet-8s/run.json) | NVIDIA Parakeet TDT 0.6B v3, int8 (sherpa-onnx), pieces ≤ 8 s | 0.7.5 (69f39ba) | **6.4 %** | 3.1 % | 9.7 % | 9.1 % | 4.9 % | 67/93 | 9 words | ×30.6 | 2 s | 1.69 GB | Apple M2, 8 GB, macOS 27.0.1 |
| [2026-12-22-whisper-faster-cpu](2026-12-22-whisper-faster-cpu/run.json) | Whisper large-v3-turbo, faster-whisper 1.2.1 + CTranslate2 4.9.0, cpu/int8 | 0.7.5 (69f39ba) | **3.3 %** | 2.2 % | 2.8 % | 4.4 % | 2.7 % | 80/93 | 28 words | ×1.9 | 15 s | 2.12 GB | Apple M2, 8 GB, macOS 27.0.1 |
| [2026-12-22-whisper-faster-cpu-ct2-4.9.0](2026-12-22-whisper-faster-cpu-ct2-4.9.0/run.json) | Whisper large-v3-turbo, faster-whisper 1.2.1 + CTranslate2 4.9.0, cpu/int8 | 0.7.5 (90967c7, modified) | **3.3 %** | 2.2 % | 2.8 % | 4.4 % | 2.7 % | 80/93 | 28 words | ×2.3 | 10 s | 1.8 GB | Apple M2, 8 GB, macOS 27.0.1 |
| [2026-12-22-whisper-faster-cpu-ct2-4.9.4](2026-12-22-whisper-faster-cpu-ct2-4.9.4/run.json) | Whisper large-v3-turbo, faster-whisper 1.2.1 + CTranslate2 4.9.4, cpu/int8 | 0.7.5 (90967c7, modified) | **3.3 %** | 2.2 % | 2.8 % | 4.4 % | 2.7 % | 80/93 | 28 words | ×2.9 | 11 s | 1.62 GB | Apple M2, 8 GB, macOS 27.0.1 |
| [2026-12-22-whisper-faster-cpu-no-silence-threshold](2026-12-22-whisper-faster-cpu-no-silence-threshold/run.json) (partial) | Whisper large-v3-turbo, faster-whisper 1.2.1 + CTranslate2 4.9.0, cpu/int8, silence threshold off | 0.7.5 (69f39ba) | **3.8 %** | — | 3.4 % | 3.8 % | — | 14/19 | 28 words | ×2.5 | 12 s | 2.2 GB | Apple M2, 8 GB, macOS 27.0.1 |
| [2026-12-22-whisper-mlx](2026-12-22-whisper-mlx/run.json) | Whisper large-v3-turbo, mlx-whisper 0.4.3 (Mac) | 0.7.5 (69f39ba) | **4.0 %** | 2.6 % | 9.9 % | 4.3 % | 2.9 % | 80/93 | 51 words | ×4.2 | 11 s | 0.71 GB + 2.66 GB GPU | Apple M2, 8 GB, macOS 27.0.1 |
| [2026-12-22-whisper-mlx-no-silence-threshold](2026-12-22-whisper-mlx-no-silence-threshold/run.json) | Whisper large-v3-turbo, mlx-whisper 0.4.3 (Mac), silence threshold off | 0.7.5 (69f39ba) | **3.6 %** | 3.3 % | 4.0 % | 4.1 % | 2.5 % | 81/93 | 47 words | ×4.4 | 7 s | 0.88 GB + 2.66 GB GPU | Apple M2, 8 GB, macOS 27.0.1 |

## Per meeting (WER)

| Meeting | Languages | 2026-12-22-parakeet | 2026-12-22-parakeet-8s | 2026-12-22-whisper-faster-cpu | 2026-12-22-whisper-faster-cpu-ct2-4.9.0 | 2026-12-22-whisper-faster-cpu-ct2-4.9.4 | 2026-12-22-whisper-faster-cpu-no-silence-threshold | 2026-12-22-whisper-mlx | 2026-12-22-whisper-mlx-no-silence-threshold |
|---|---|---|---|---|---|---|---|---|---|
| `standup` | en | 2.8 % | 3.7 % | 1.2 % | 1.2 % | 1.2 % | — | 1.8 % | 1.5 % |
| `one_on_one` | fr | 6.8 % | 14.1 % | 2.2 % | 2.2 % | 2.2 % | — | 3.2 % | 3.0 % |
| `client` | en | 4.0 % | 3.5 % | 2.9 % | 2.9 % | 2.9 % | — | 2.9 % | 2.6 % |
| `workshop` | en+fr | 15.3 % | 10.7 % | 8.7 % | 8.7 % | 8.7 % | — | 9.4 % | 9.6 % |
| `interview` | en | 2.7 % | 2.7 % | 2.3 % | 2.3 % | 2.3 % | — | 2.7 % | 1.9 % |
| `allhands` | en | 2.5 % | 2.9 % | 2.1 % | 2.1 % | 2.1 % | — | 2.5 % | 6.2 % |
| `revue_projet` | fr | 4.0 % | 5.1 % | 3.4 % | 3.4 % | 3.4 % | 3.4 % | 16.9 % | 5.1 % |
| `client_bilingue` | en+fr | 3.2 % | 4.4 % | 0.6 % | 0.6 % | 0.6 % | — | 0.3 % | 0.3 % |
| `pipeline` | en | 3.0 % | 4.4 % | 2.4 % | 2.4 % | 2.4 % | — | 2.4 % | 2.4 % |
| `retro` | en+fr | 20.1 % | 15.6 % | 8.0 % | 8.0 % | 8.0 % | — | 9.6 % | 8.0 % |
| `proyecto_es` | other | 3.7 % | 4.4 % | 2.9 % | 2.9 % | 2.9 % | — | 2.6 % | 2.6 % |
| `kunde_de` | other | 2.8 % | 2.8 % | 3.7 % | 3.7 % | 3.7 % | — | 4.2 % | 4.2 % |
| `one_on_one_pt` | other | 1.6 % | 4.7 % | 1.6 % | 1.6 % | 1.6 % | — | 1.6 % | 1.6 % |
| `workshop_it` | other | 6.0 % | 7.9 % | 2.3 % | 2.3 % | 2.3 % | — | 3.3 % | 1.4 % |
| `engine` | en+fr | 6.5 % | 8.7 % | 3.9 % | 3.9 % | 3.9 % | 3.8 % | 3.5 % | 3.3 % |

## Notes

- **2026-12-22-parakeet** — First run, made with this script's first version (same engine code); run.json written right after, same Mac, packages and Hesper commit. Settings: languages detected by the model (it can't be told), chunk_s 25.0, threads 4, provider cpu, decoding greedy_search. Packages: python 3.12.15, mlx-whisper 0.4.3, mlx 0.32.4, sherpa-onnx 1.13.8, numpy 2.5.4.
- **2026-12-22-parakeet-8s** — Pieces of at most 8 s instead of 25 s, to see whether shorter pieces help with meetings mixing English and French. First run, made with this script's first version (same engine code); run.json written right after, same Mac, packages and Hesper commit. Settings: languages detected by the model (it can't be told), chunk_s 8.0, threads 4, provider cpu, decoding greedy_search. Packages: python 3.12.15, mlx-whisper 0.4.3, mlx 0.32.4, sherpa-onnx 1.13.8, numpy 2.5.4.
- **2026-12-22-whisper-faster-cpu** — Hesper's PC path, run on the Mac's CPU (as on a PC without an NVIDIA GPU). First run, made with this script's first version (same engine code); run.json written right after, same Mac, packages and Hesper commit. Settings: languages the meeting's own + en (en,fr for engine), silence_threshold True. Packages: python 3.12.15, faster-whisper 1.2.1, ctranslate2 4.9.0, numpy 2.5.5.
- **2026-12-22-whisper-faster-cpu-ct2-4.9.0** — CTranslate2 4.9.0 again, in a separate environment, right after the 4.9.4 run and in the same conditions, to compare speeds (the first 4.9.0 run, 2026-12-22-whisper-faster-cpu, has uneven timings). 'modified': uv.lock already pins 4.9.4, not committed yet. Settings: languages the meeting's own + en (en,fr for engine), silence_threshold True. Packages: python 3.12.15, faster-whisper 1.2.1, ctranslate2 4.9.0, numpy 2.5.5.
- **2026-12-22-whisper-faster-cpu-ct2-4.9.4** — CTranslate2 4.9.0 -> 4.9.4 (pyproject.toml/uv.lock changed, not committed yet: that is the 'modified' flag). Compare with 2026-12-22-whisper-faster-cpu-ct2-4.9.0, run right after in the same conditions. Settings: languages the meeting's own + en (en,fr for engine), silence_threshold True. Packages: python 3.12.15, faster-whisper 1.2.1, ctranslate2 4.9.4, numpy 2.5.5.
- **2026-12-22-whisper-faster-cpu-no-silence-threshold** — Hesper's PC path on the Mac's CPU without hallucination_silence_threshold, on the two meetings where the threshold dropped speech. Timings not comparable: other work ran on the Mac at the same time. First run, made with this script's first version (same engine code); run.json written right after, same Mac, packages and Hesper commit. Settings: languages the meeting's own + en (en,fr for engine), silence_threshold False. Packages: python 3.12.15, faster-whisper 1.2.1, ctranslate2 4.9.0, numpy 2.5.5.
- **2026-12-22-whisper-mlx** — Hesper's Mac path. First run, made with this script's first version (same engine code); run.json written right after, same Mac, packages and Hesper commit. Settings: languages the meeting's own + en (en,fr for engine), silence_threshold True. Packages: python 3.12.15, mlx-whisper 0.4.3, mlx 0.32.4, sherpa-onnx 1.13.8, numpy 2.5.4.
- **2026-12-22-whisper-mlx-no-silence-threshold** — Hesper's Mac path without hallucination_silence_threshold (Hesper sets 2.0): does it bring back the speech it dropped, and does it let Whisper invent text? Timings not comparable: other work ran on the Mac at the same time. First run, made with this script's first version (same engine code); run.json written right after, same Mac, packages and Hesper commit. Settings: languages the meeting's own + en (en,fr for engine), silence_threshold False. Packages: python 3.12.15, mlx-whisper 0.4.3, mlx 0.32.4, sherpa-onnx 1.13.8, numpy 2.5.4.
