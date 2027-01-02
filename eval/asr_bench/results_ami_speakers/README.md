# Speaker separation on AMI meetings

Written by `ami_speakers.py score`. Same words in every run (from the ami.py run named); cpWER − WER = words given to the wrong person. Labels: those holding ≥ 1 % of the words, then how many meetings got the right number (AMI: 4, EN2009b: 3). `small-*`, `large-*`, `app-*`: segmentation, the app's method before 2027-01 (threshold = its clustering threshold). `pieces-*` (one pass) and `p2-*` (two passes: pieces, then voices merged; threshold-merge in the name), `words-*`: a voiceprint per piece of transcript between pauses, the app's method since 2027-01 (threshold = how alike two pieces must be). Its settings were chosen on the 4 quick meetings (`-quick`) and checked on the 6 others (`-heldout`; `app-heldout` = segmentation on those 6). `ss-*`: a voice with under that share of the speech joins the closest one (tried for 0.8.0, dropped: it merged real people who spoke little, see `ami_quiet.py`; 0.8.0 merges a small voice only if it sounds like a bigger one). `words-final`, `segmentation-final`: 0.8.0's method and 0.7.6's, on the words of 0.8.0's code (TheWhisper). `v-*`: segmentation's turns (from `small-0.6-turns`), words assigned another way.

| Run | Method | Embedding | Threshold | Merge | WER | cpWER | cpWER − WER | Right count | Small labels | Time |
|---|---|---|---|---|---|---|---|---|---|---|
| app-heldout | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 19.9% | **33.3%** | 13.4 | 6/6 | 39 | 0.0 min |
| app-quick | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 22.8% | **31.5%** | 8.7 | 3/4 | 16 | 0.0 min |
| large-0.6 | segmentation | nemo_en_titanet_large.onnx | 0.6 | – | 20.8% | **32.4%** | 11.6 | 8/10 | 49 | 59.3 min |
| p2-0.45-0.6-heldout | words | nemo_en_titanet_small.onnx | 0.45 | 0.6 | 19.9% | **24.5%** | 4.6 | 3/6 | 1 | 1.4 min |
| p2-0.45-0.6-quick | words | nemo_en_titanet_small.onnx | 0.45 | 0.6 | 22.8% | **22.7%** | -0.1 | 4/4 | 1 | 0.7 min |
| p2-0.45-0.7-quick | words | nemo_en_titanet_small.onnx | 0.45 | 0.7 | 22.8% | **24.0%** | 1.2 | 3/4 | 1 | 0.6 min |
| p2-0.5-0.6-quick | words | nemo_en_titanet_small.onnx | 0.5 | 0.6 | 22.8% | **25.0%** | 2.2 | 3/4 | 1 | 0.7 min |
| p2-0.5-0.7-heldout | words | nemo_en_titanet_small.onnx | 0.5 | 0.7 | 19.9% | **25.5%** | 5.6 | 3/6 | 3 | 1.4 min |
| p2-0.5-0.7-quick | words | nemo_en_titanet_small.onnx | 0.5 | 0.7 | 22.8% | **23.8%** | 1.1 | 3/4 | 1 | 0.7 min |
| p2-0.55-0.6-quick | words | nemo_en_titanet_small.onnx | 0.55 | 0.6 | 22.8% | **25.4%** | 2.7 | 2/4 | 1 | 0.7 min |
| p2-0.55-0.7-quick | words | nemo_en_titanet_small.onnx | 0.55 | 0.7 | 22.8% | **23.5%** | 0.7 | 3/4 | 2 | 0.7 min |
| p2-0.6-0.6-quick | words | nemo_en_titanet_small.onnx | 0.6 | 0.6 | 22.8% | **25.4%** | 2.6 | 2/4 | 1 | 1.6 min |
| p2-0.6-0.65-quick | words | nemo_en_titanet_small.onnx | 0.6 | 0.65 | 22.8% | **23.1%** | 0.4 | 3/4 | 1 | 0.9 min |
| p2-0.6-0.7-heldout | words | nemo_en_titanet_small.onnx | 0.6 | 0.7 | 19.9% | **25.4%** | 5.5 | 5/6 | 5 | 1.9 min |
| p2-0.6-0.7-quick | words | nemo_en_titanet_small.onnx | 0.6 | 0.7 | 22.8% | **23.4%** | 0.6 | 3/4 | 2 | 1.0 min |
| p2-0.65-0.6-quick | words | nemo_en_titanet_small.onnx | 0.65 | 0.6 | 22.8% | **23.1%** | 0.3 | 3/4 | 1 | 1.0 min |
| p2-0.65-0.65-quick | words | nemo_en_titanet_small.onnx | 0.65 | 0.65 | 22.8% | **23.1%** | 0.3 | 3/4 | 1 | 1.0 min |
| p2-0.65-0.7-heldout | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 19.9% | **25.1%** | 5.2 | 5/6 | 2 | 2.0 min |
| p2-0.65-0.7-quick | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 22.8% | **23.6%** | 0.8 | 2/4 | 1 | 1.0 min |
| pieces-0.3-quick | words | nemo_en_titanet_small.onnx | 0.3 | – | 22.8% | **30.4%** | 7.7 | 2/4 | 1 | 0.6 min |
| pieces-0.35-heldout | words | nemo_en_titanet_small.onnx | 0.35 | – | 19.9% | **27.7%** | 7.8 | 3/6 | 4 | 1.2 min |
| pieces-0.35-quick | words | nemo_en_titanet_small.onnx | 0.35 | – | 22.8% | **22.7%** | -0.0 | 4/4 | 1 | 0.7 min |
| pieces-0.4-heldout | words | nemo_en_titanet_small.onnx | 0.4 | – | 19.9% | **32.0%** | 12.1 | 3/6 | 7 | 1.4 min |
| pieces-0.4-quick | words | nemo_en_titanet_small.onnx | 0.4 | – | 22.8% | **24.8%** | 2.0 | 3/4 | 3 | 0.7 min |
| pieces-0.45-quick | words | nemo_en_titanet_small.onnx | 0.45 | – | 22.8% | **29.3%** | 6.5 | 1/4 | 3 | 0.7 min |
| pieces-0.5-quick | words | nemo_en_titanet_small.onnx | 0.5 | – | 22.8% | **38.2%** | 15.5 | 0/4 | 6 | 0.6 min |
| pieces-0.6-quick | words | nemo_en_titanet_small.onnx | 0.6 | – | 22.8% | **60.4%** | 37.7 | 0/4 | 6 | 0.7 min |
| segmentation-final | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 22.1% | **32.5%** | 10.4 | 9/10 | 51 | 0.0 min |
| small-0.6 | segmentation | nemo_en_titanet_small.onnx | 0.6 | – | 20.8% | **32.7%** | 11.9 | 9/10 | 55 | 27.6 min |
| small-0.6-turns | segmentation | nemo_en_titanet_small.onnx | 0.6 | – | 20.8% | **32.7%** | 11.9 | 9/10 | 55 | 27.7 min |
| ss-0-heldout | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 21.5% | **29.0%** | 7.5 | 2/6 | 7 | 2.2 min |
| ss-0-quick | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 23.3% | **26.3%** | 3.0 | 2/4 | 4 | 0.9 min |
| ss-0.02-quick | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 23.3% | **24.2%** | 0.9 | 3/4 | 1 | 0.8 min |
| ss-0.03-heldout | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 21.5% | **26.5%** | 4.9 | 5/6 | 0 | 1.8 min |
| ss-0.03-quick | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 23.3% | **24.2%** | 0.9 | 3/4 | 1 | 0.8 min |
| ss-0.05-quick | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 23.3% | **24.1%** | 0.8 | 3/4 | 0 | 0.8 min |
| ss-0.08-quick | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 23.3% | **25.6%** | 2.3 | 2/4 | 0 | 1.0 min |
| v-no-snap | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 20.8% | **33.1%** | 12.3 | 9/10 | 56 | 0.0 min |
| v-shorter | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 20.8% | **33.3%** | 12.5 | 9/10 | 56 | 0.0 min |
| v-shorter-no-snap | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 20.8% | **33.1%** | 12.3 | 9/10 | 56 | 0.0 min |
| v-thewhisper-words | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 22.1% | **32.5%** | 10.4 | 9/10 | 51 | 0.0 min |
| v-whisper-words | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 27.2% | **36.6%** | 9.5 | 9/10 | 51 | 0.0 min |
| v-whisper-words-shorter | segmentation (reused turns) | nemo_en_titanet_small.onnx | 0.6 | – | 27.2% | **37.3%** | 10.2 | 9/10 | 52 | 0.0 min |
| words-final | words | nemo_en_titanet_small.onnx | 0.65 | 0.7 | 22.1% | **27.2%** | 5.1 | 6/10 | 6 | 3.1 min |
