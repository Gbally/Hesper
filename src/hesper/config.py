"""Settings, with optional overrides from config.toml at the project root."""

import os
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

from .hardware import IS_MAC

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Data dir: the project folder when run from source, ~/Library/Application Support/Hesper
# when run by the menu bar app (which sets HESPER_HOME).
HOME = Path(os.environ.get("HESPER_HOME", PROJECT_ROOT))
CONFIG_FILE = HOME / "config.toml"
MODELS_DIR = HOME / "models"


@dataclass
class Config:
    # Where meeting folders are created.
    notes_dir: str = "~/Documents/MeetingNotes"
    # Your name in transcripts (everything from the mic track).
    me: str = "Me"
    # Only capture audio from this app (e.g. "Microsoft Teams"); empty = all system audio.
    app: str = ""

    # Speech-to-text: an MLX Whisper repo on a Mac; elsewhere a faster-whisper model (a name it
    # knows, like "large-v3-turbo", or a CTranslate2 repo on Hugging Face). TheWhisper, TheStage AI's
    # retrained turbo, converted for Hesper: on 10 AMI meetings 22.1 % of words wrong instead of
    # 27.2 % on a Mac (eval/asr_bench/results_ami).
    whisper_model: str = ("Nibjorg/thewhisper-large-v3-turbo-mlx" if IS_MAC
                          else "Nibjorg/thewhisper-large-v3-turbo-ct2")
    # "" = auto-detect (one language per track); "en" = English only; "en,fr" = the meeting
    # may switch between these languages (detected every few seconds).
    language: str = ""
    # Names / jargon that Whisper should spell correctly, e.g. "FlagQuest, Supabase, Kubernetes".
    vocabulary: str = ""

    # Speaker separation. "words" (default since 2027-01): voiceprints of the transcript's pieces of
    # speech, grouped by voice (diarize.speakers_from_words). "segmentation": the method before, a
    # speech-segmentation model + clustering, run beside Whisper.
    speaker_method: str = "words"
    # For "segmentation" only: clustering threshold (lower = more speakers), 0 < x < 1. Fine enough
    # not to glue two people together (0.7 did, with 4+ voices); the extra splits are merged
    # back afterwards (matching voiceprints, the calendar's head count).
    diarization_threshold: float = 0.6

    # Summary. backend = "mlx" (in-process, the Mac's), "llama" (llama.cpp's server, started by the
    # engine: other PCs, and a Mac when llm_model is a GGUF "repo:quant") or "openai" (Ollama / LM Studio).
    llm_backend: str = "mlx" if IS_MAC else "llama"
    llm_model: str = "mlx-community/Qwen3-8B-4bit" if IS_MAC else "unsloth/Qwen3.5-4B-GGUF:Q4_K_M"
    # For llm_backend = "llama": llama-server(.exe); "" = models/llama.cpp/ or on the PATH.
    llama_server: str = ""
    # For llm_backend = "openai": Ollama = http://localhost:11434/v1, LM Studio = http://localhost:1234/v1
    llm_url: str = "http://localhost:11434/v1"
    # Language of the notes: "auto" = the meeting's main language, or e.g. "English".
    summary_language: str = "auto"
    # To-dos the model found, checked once more one by one ("is it a real to-do?"): "standard",
    # "strict" (drops more noise, and a few more real ones) or "off".
    todo_filter: str = "standard"
    # How far that check's two thresholds move (sure, floor): worked out from your choices before each
    # meeting's notes (tuning.py), not set by hand.
    todo_shift: tuple = (0.0, 0.0)
    # How much detail: "detailed" (long, full context), "standard", or "brief" (bullets only).
    summary_style: str = "standard"
    # Default meeting type: general, one_on_one, standup, client, interview, workshop.
    template: str = "general"
    # Transcripts longer than this (in tokens) are summarized in chunks first.
    max_context_tokens: int = 20000

    @property
    def notes_path(self) -> Path:
        return Path(self.notes_dir).expanduser()


def is_gguf(model: str) -> bool:
    """A llama.cpp model ("repo:quant"), not a Hugging Face repo: on a Mac, those MLX can't run."""
    return ":" in model


def load_config() -> Config:
    cfg = Config()
    if CONFIG_FILE.exists():
        data = tomllib.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        known = {f.name for f in fields(Config)}
        for key, value in data.items():
            if key not in known:
                raise SystemExit(f"config.toml: unknown setting '{key}'")
            setattr(cfg, key, value)
    if cfg.llm_backend == "mlx" and is_gguf(cfg.llm_model):
        cfg.llm_backend = "llama"
    return cfg
