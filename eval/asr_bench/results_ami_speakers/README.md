# Speaker separation on AMI meetings

Written by `ami_speakers.py score`. Same words in every run (from the ami.py run named); cpWER − WER = words given to the wrong person. Labels: those holding ≥ 1 % of the words, then how many meetings got the right number (AMI: 4, EN2009b: 3). `pieces-*`: a voiceprint per piece of transcript between pauses (`--method pieces`); its threshold was chosen on the 4 quick meetings (`-quick`) and checked on the 6 others (`-heldout`; `app-heldout` = the app's method on those 6). `v-*`: the app's turns (from `small-0.6-turns`), words assigned another way.

| Run | Embedding | Threshold | WER | cpWER | cpWER − WER | Right count | Small labels | Time |
|---|---|---|---|---|---|---|---|---|
| app-heldout | nemo_en_titanet_small.onnx | 0.6 | 19.9% | **33.3%** | 13.4 | 6/6 | 39 | 0.0 min |
| app-quick | nemo_en_titanet_small.onnx | 0.6 | 22.8% | **31.5%** | 8.7 | 3/4 | 16 | 0.0 min |
| large-0.6 | nemo_en_titanet_large.onnx | 0.6 | 20.8% | **32.4%** | 11.6 | 8/10 | 49 | 59.3 min |
| pieces-0.3-quick | nemo_en_titanet_small.onnx | 0.3 | 22.8% | **30.4%** | 7.7 | 2/4 | 1 | 0.6 min |
| pieces-0.35-heldout | nemo_en_titanet_small.onnx | 0.35 | 19.9% | **27.7%** | 7.8 | 3/6 | 4 | 1.2 min |
| pieces-0.35-quick | nemo_en_titanet_small.onnx | 0.35 | 22.8% | **22.7%** | -0.0 | 4/4 | 1 | 0.7 min |
| pieces-0.4-heldout | nemo_en_titanet_small.onnx | 0.4 | 19.9% | **32.0%** | 12.1 | 3/6 | 7 | 1.4 min |
| pieces-0.4-quick | nemo_en_titanet_small.onnx | 0.4 | 22.8% | **24.8%** | 2.0 | 3/4 | 3 | 0.7 min |
| pieces-0.45-quick | nemo_en_titanet_small.onnx | 0.45 | 22.8% | **29.3%** | 6.5 | 1/4 | 3 | 0.7 min |
| pieces-0.5-quick | nemo_en_titanet_small.onnx | 0.5 | 22.8% | **38.2%** | 15.5 | 0/4 | 6 | 0.6 min |
| pieces-0.6-quick | nemo_en_titanet_small.onnx | 0.6 | 22.8% | **60.4%** | 37.7 | 0/4 | 6 | 0.7 min |
| small-0.6 | nemo_en_titanet_small.onnx | 0.6 | 20.8% | **32.7%** | 11.9 | 9/10 | 55 | 27.6 min |
| small-0.6-turns | nemo_en_titanet_small.onnx | 0.6 | 20.8% | **32.7%** | 11.9 | 9/10 | 55 | 27.7 min |
| v-no-snap | nemo_en_titanet_small.onnx | 0.6 | 20.8% | **33.1%** | 12.3 | 9/10 | 56 | 0.0 min |
| v-shorter | nemo_en_titanet_small.onnx | 0.6 | 20.8% | **33.3%** | 12.5 | 9/10 | 56 | 0.0 min |
| v-shorter-no-snap | nemo_en_titanet_small.onnx | 0.6 | 20.8% | **33.1%** | 12.3 | 9/10 | 56 | 0.0 min |
| v-whisper-words | nemo_en_titanet_small.onnx | 0.6 | 27.2% | **36.6%** | 9.5 | 9/10 | 51 | 0.0 min |
| v-whisper-words-shorter | nemo_en_titanet_small.onnx | 0.6 | 27.2% | **37.3%** | 10.2 | 9/10 | 52 | 0.0 min |
