# Speech-to-text on AMI meetings

Written by `ami.py score`. Word error rate over all the meetings run (words weighted), the benchmark's scoring, over the part of each meeting AMI wrote down. Time: minutes per hour of audio, model loading left out. Memory: the largest footprint while transcribing (GPU included). WER dev part: without EN2006a and EN2009b, which are in the training part of AMI's own partition (a model may have learned from them).

| Run | Engine | Meetings | WER | WER dev part | Missing | Wrong | Extra | Time | Memory |
|---|---|---|---|---|---|---|---|---|---|
| 2027-01-01-cohere-nano-all | cohere-mlx: CohereLabs/cohere-transcribe-2.0-nano (mode verbatim) | 10 | **24.9%** | 24.5% | 17.2% | 5.0% | 2.7% | 1.7 | 5.85 GB |
| 2027-01-01-cohere-nano-cache1 | cohere-mlx: CohereLabs/cohere-transcribe-2.0-nano (mode verbatim) | 2 | **25.4%** | 18.9% | 14.4% | 6.7% | 4.3% | 1.8 | 4.68 GB |
| 2027-01-01-cohere-nano-fixed-all | cohere-mlx: CohereLabs/cohere-transcribe-2.0-nano (mode verbatim) | 10 | **20.9%** | 18.6% | 13.2% | 4.8% | 2.9% | 1.3 | 3.02 GB |
| 2027-01-01-cohere-nano-verbatim | cohere-mlx: CohereLabs/cohere-transcribe-2.0-nano (mode verbatim) | 4 | **22.8%** | 18.9% | 13.6% | 5.5% | 3.7% | 4.6 | 8.01 GB |
| 2027-01-01-parakeet-sherpa | parakeet: NVIDIA Parakeet TDT 0.6B v3, int8 (sherpa-onnx) (chunk_s 25.0) | 4 | **34.5%** | 37.7% | 26.6% | 5.1% | 2.8% | 4.5 | 7.06 GB |
| 2027-01-01-thewhisper-8bit-all | whisper-mlx: eval/asr_bench/work/models/thewhisper-turbo-mlx-8bit | 10 | **22.1%** | 20.0% | 15.0% | 4.6% | 2.5% | 11.7 | 3.46 GB |
| 2027-01-01-thewhisper-all | whisper-mlx: eval/asr_bench/work/models/thewhisper-turbo-mlx | 10 | **22.1%** | 20.0% | 15.0% | 4.6% | 2.5% | 10.4 | 3.96 GB |
| 2027-01-01-thewhisper-quick | whisper-mlx: eval/asr_bench/work/models/thewhisper-turbo-mlx | 4 | **23.4%** | 20.8% | 14.8% | 5.4% | 3.2% | 14.6 | 3.89 GB |
| 2027-01-01-whisper-adaptive-cache1 | whisper-mlx: mlx-community/whisper-large-v3-turbo | 2 | **27.6%** | 27.6% | 20.4% | 4.8% | 2.4% | 7.9 | 3.71 GB |
| 2027-01-01-whisper-fixed-all | whisper-mlx: mlx-community/whisper-large-v3-turbo | 10 | **27.2%** | 23.6% | 20.7% | 4.9% | 1.7% | 9.5 | 4.06 GB |
| 2027-01-01-whisper-mlx | whisper-mlx: mlx-community/whisper-large-v3-turbo | 4 | **38.2%** | 39.3% | 31.2% | 5.3% | 1.6% | 6.8 | 6.27 GB |
| 2027-01-01-whisper-mlx-adaptive-silence | whisper-mlx: mlx-community/whisper-large-v3-turbo | 4 | **29.0%** | 24.4% | 21.0% | 5.7% | 2.3% | 10.3 | 6.06 GB |
| 2027-01-02-stray-words | whisper-mlx: Nibjorg/thewhisper-large-v3-turbo-mlx | 10 | **22.1%** | 20.0% | 15.1% | 4.6% | 2.5% | 10.3 | 4.07 GB |
| 2027-01-02-thewhisper-ct2-cpu-quick | whisper-faster: eval/asr_bench/work/models/thewhisper-turbo-ct2 | 4 | **24.0%** | 21.3% | 15.1% | 5.6% | 3.3% | 25.7 | 4.78 GB |
| 2027-01-02-thewhisper-final | whisper-mlx: Nibjorg/thewhisper-large-v3-turbo-mlx | 10 | **22.2%** | 20.0% | 15.1% | 4.6% | 2.5% | 10.4 | 4.62 GB |
| 2027-01-02-whisper-faster-cpu-quick | whisper-faster: large-v3-turbo | 4 | **28.1%** | 23.3% | 20.2% | 5.6% | 2.3% | 24.5 | 4.76 GB |

## Per meeting (WER)

| Run | ES2011a | ES2011c | IS1008b | IS1008d | TS3004a | TS3004c | IB4001 | IB4004 | EN2006a | EN2009b |
|---|---|---|---|---|---|---|---|---|---|---|
| 2027-01-01-cohere-nano-all | 18.9% | 16.1% | 10.1% | 16.1% | 22.7% | 57.3% | 17.2% | 20.3% | 24.3% | 27.3% |
| 2027-01-01-cohere-nano-cache1 | 18.9% | — | — | — | — | — | — | — | — | 27.3% |
| 2027-01-01-cohere-nano-fixed-all | 18.9% | 16.1% | 10.1% | 16.1% | 22.7% | 24.2% | 17.2% | 20.3% | 24.3% | 27.3% |
| 2027-01-01-cohere-nano-verbatim | 18.9% | — | — | 16.1% | 22.7% | — | — | — | — | 27.3% |
| 2027-01-01-parakeet-sherpa | 29.8% | — | — | 17.9% | 71.7% | — | — | — | — | 30.7% |
| 2027-01-01-thewhisper-8bit-all | 21.1% | 19.6% | 11.2% | 16.5% | 25.5% | 24.8% | 18.7% | 20.9% | 26.9% | 26.6% |
| 2027-01-01-thewhisper-all | 21.1% | 19.6% | 11.4% | 16.7% | 26.0% | 24.9% | 18.8% | 20.7% | 26.8% | 26.5% |
| 2027-01-01-thewhisper-quick | 21.4% | — | — | 16.7% | 26.0% | — | — | — | — | 26.4% |
| 2027-01-01-whisper-adaptive-cache1 | 25.7% | — | — | — | 29.2% | — | — | — | — | — |
| 2027-01-01-whisper-fixed-all | 25.7% | 24.0% | 12.9% | 20.1% | 29.2% | 29.0% | 20.0% | 25.9% | 35.3% | 34.4% |
| 2027-01-01-whisper-mlx | 32.0% | — | — | 20.1% | 71.8% | — | — | — | — | 36.9% |
| 2027-01-01-whisper-mlx-adaptive-silence | 25.7% | — | — | 20.1% | 29.2% | — | — | — | — | 34.4% |
| 2027-01-02-stray-words | 21.1% | 19.3% | 11.4% | 16.7% | 25.8% | 24.9% | 18.8% | 20.8% | 27.0% | 26.4% |
| 2027-01-02-thewhisper-ct2-cpu-quick | 22.3% | — | — | 17.5% | 25.5% | — | — | — | — | 27.1% |
| 2027-01-02-thewhisper-final | 21.1% | 19.4% | 11.4% | 16.7% | 25.9% | 24.9% | 18.8% | 20.7% | 27.1% | 26.4% |
| 2027-01-02-whisper-faster-cpu-quick | 24.9% | — | — | 18.1% | 29.3% | — | — | — | — | 33.6% |
