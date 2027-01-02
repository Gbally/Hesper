---
license: cc-by-4.0
base_model: TheStageAI/thewhisper-large-v3-turbo
base_model_relation: quantized
library_name: ctranslate2
pipeline_tag: automatic-speech-recognition
tags:
- whisper
- faster-whisper
- ctranslate2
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

# TheWhisper large-v3 turbo for faster-whisper (CTranslate2)

[TheWhisper large-v3 turbo](https://huggingface.co/TheStageAI/thewhisper-large-v3-turbo) by TheStage AI, a
retrained version of OpenAI's Whisper large-v3 turbo, converted to the CTranslate2 format that
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) loads. It was made for
[Hesper](https://github.com/Gbally/Hesper), an open-source meeting-notes app that runs everything on your own
computer; Hesper uses it on Windows and Linux.

## What changed from the original

Only the file format. The weights are TheStage AI's, stored in float16 (on a CPU, CTranslate2 turns them into
int8 when it loads them, as with any faster-whisper model). Nothing was retrained. Word timestamps use the
checkpoint's own alignment heads, from its `generation_config.json`.

## How it was made

From the original's revision `6990767a4b1c15bd7d3a77ba6953236bc8acdb1d`, with ctranslate2 4.9.4,
transformers 5.27.1 and torch 2.16.0:

```
ct2-transformers-converter --model TheStageAI/thewhisper-large-v3-turbo --output_dir thewhisper-large-v3-turbo-ct2 \
    --copy_files tokenizer.json preprocessor_config.json --quantization float16
```

## Use

```python
from faster_whisper import WhisperModel

model = WhisperModel("Nibjorg/thewhisper-large-v3-turbo-ct2", device="cpu", compute_type="int8")
segments, info = model.transcribe("meeting.wav", word_timestamps=True)
```

## Scores

Measured with Hesper's own Windows/Linux transcription path (faster-whisper, silence removed, vocabulary
prompt, hallucination filters) and its test tools
([`eval/asr_bench`](https://github.com/Gbally/Hesper/tree/main/eval/asr_bench)), on the CPU of an Apple M2
(8 GB, int8), against the Whisper turbo Hesper used before
([mobiuslabsgmbh/faster-whisper-large-v3-turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo)).

| Test | Whisper large-v3 turbo | This model |
|---|---|---|
| 4 AMI meetings, 1.8 h, words wrong (WER) | 28.1 % | **24.0 %** |
| …the 3 of them in AMI's development part | 23.3 % | **21.3 %** |
| Time (minutes per hour of audio) | **24.5** | 25.7 |
| Memory (largest footprint) | 4.76 GB | 4.78 GB |

AMI: ES2011a, IS1008d, TS3004a (development part) and EN2009b (training part: a model may have learned from
it), scored over the annotated part with Whisper's English normalizer. The same model converted for Apple's
MLX ([Nibjorg/thewhisper-large-v3-turbo-mlx](https://huggingface.co/Nibjorg/thewhisper-large-v3-turbo-mlx))
scores 22.1 % against 27.2 % on 10 AMI meetings.

## License and credits

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), like the original. TheWhisper © TheStage AI
([TheStageAI/thewhisper-large-v3-turbo](https://huggingface.co/TheStageAI/thewhisper-large-v3-turbo)), based on
[OpenAI Whisper](https://github.com/openai/whisper) (MIT). This repository only changes the file format.
