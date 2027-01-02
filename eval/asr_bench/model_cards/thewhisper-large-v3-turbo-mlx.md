---
license: cc-by-4.0
base_model: TheStageAI/thewhisper-large-v3-turbo
base_model_relation: quantized
library_name: mlx
pipeline_tag: automatic-speech-recognition
tags:
- whisper
- mlx
- mlx-whisper
- apple-silicon
- speech-recognition
- hesper
language:
- en
- ar
- bg
- bn
- cs
- da
- de
- el
- es
- et
- fa
- fi
- fr
- hi
- hr
- hu
- id
- it
- ja
- ko
- lt
- lv
- ms
- mt
- nl
- 'no'
- pl
- pt
- ro
- ru
- sk
- sl
- sv
- th
- tl
- tr
- uk
- vi
- zh
---

# TheWhisper large-v3 turbo for MLX

[TheWhisper large-v3 turbo](https://huggingface.co/TheStageAI/thewhisper-large-v3-turbo) by TheStage AI, a
retrained version of OpenAI's Whisper large-v3 turbo, converted to the format that
[mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper) loads on Apple silicon, in float16.
It was made for [Hesper](https://github.com/Gbally/Hesper), an
open-source meeting-notes app that runs everything on your own computer; Hesper uses it on Macs.

## What changed from the original

- The file format: tensor names and layout as mlx-whisper expects them (the same mapping as mlx-whisper's own
  converter), in float16 (the original is float32).
- Nothing was retrained. Word timestamps use the checkpoint's own alignment heads, from its
  `generation_config.json`.

## How it was made

From the original's revision `6990767a4b1c15bd7d3a77ba6953236bc8acdb1d`, with MLX 0.32.4 and mlx-whisper 0.4.3,
by Hesper's converter
([`eval/asr_bench/convert_whisper_hf.py`](https://github.com/Gbally/Hesper/blob/main/eval/asr_bench/convert_whisper_hf.py)):

```
python eval/asr_bench/convert_whisper_hf.py TheStageAI/thewhisper-large-v3-turbo thewhisper-large-v3-turbo-mlx
```

## Use

```python
import mlx_whisper

result = mlx_whisper.transcribe("meeting.wav", path_or_hf_repo="Nibjorg/thewhisper-large-v3-turbo-mlx",
                                word_timestamps=True)
```

## Scores

Measured with Hesper's own transcription path (silence removed, vocabulary prompt, hallucination filters) and its
test tools ([`eval/asr_bench`](https://github.com/Gbally/Hesper/tree/main/eval/asr_bench)), on an Apple M2 (8 GB),
against the Whisper turbo Hesper used before
([mlx-community/whisper-large-v3-turbo](https://huggingface.co/mlx-community/whisper-large-v3-turbo)).

| Test | Whisper large-v3 turbo | This model |
|---|---|---|
| 10 AMI meetings, 5.4 h, words wrong (WER) | 27.2 % | **22.1 %** |
| …the 8 of them in AMI's development part | 23.6 % | **20.0 %** |
| 14 synthetic meetings in 6 languages, words wrong | **3.3 %** | 3.8 % |
| …names spelled right (of 93) | **80** | 77 |
| Time, AMI (minutes per hour of audio) | **9.5** | 10.4 |
| Time, synthetic meetings (times faster than real time) | ×7.3 | **×7.8** |

AMI: ES2011a/c, IS1008b/d, TS3004a/c, IB4001, IB4004 (development part) and EN2006a, EN2009b (training part: a
model may have learned from them), scored over the annotated part with Whisper's English normalizer. The
synthetic meetings are clean machine voices; real meetings are where this model gains.

## License and credits

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), like the original. TheWhisper © TheStage AI
([TheStageAI/thewhisper-large-v3-turbo](https://huggingface.co/TheStageAI/thewhisper-large-v3-turbo)), based on
[OpenAI Whisper](https://github.com/openai/whisper) (MIT). This repository only changes the file format.
