"""The notes model outside the Mac: llama.cpp's server (llama-server), started by the engine on a free
port of this machine only (127.0.0.1), the model on the GPU when there is a usable NVIDIA one
(hardware.py), stopped when the engine exits.

The model is a GGUF on Hugging Face, "repo:quant" (llama-server downloads it into models/gguf the
first time), or a local .gguf file. The server keeps what it last read: a pass over the same
transcript only reads its own instructions, as the MLX path does with its prompt cache."""

import atexit
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import MODELS_DIR, Config
from .hardware import device, ram_gb

CONTEXT = 24576  # tokens: max_context_tokens (20k) of transcript + the instructions and the answer
MODEL_GB = 3.0   # Qwen3.5 4B in Q4_K_M, for how many layers fit on the GPU

# Mixture-of-experts models bigger than the GPU's memory: the experts stay in the PC's RAM (the most used
# ones are copied to the GPU), the rest is on the GPU, and the n-gram table is read from the disk.
# Needs llama.cpp b13171: Setup.cs's on Windows, SPLIT_BUILDS elsewhere. Measured on Windows with an 8 GB
# GPU and 32 GB of RAM: 7.3 GB of GPU memory.
SPLIT_MODELS = re.compile(r"qwen4-35b-a3b", re.I)

# The llama.cpp these models run on where the app doesn't bring it, downloaded with the model: on a Mac
# (its other models run on MLX, which can't read Qwen4 yet) and on Linux (CUDA, as tested on Windows; the
# app's own Vulkan build stays for the other models). (system, machine) → archives and their SHA-256.
SPLIT_RELEASE = "b13171"
SPLIT_BUILDS = {
    ("darwin", "arm64"): [
        ("llama-b13171-bin-macos-arm64.tar.gz", "2aabc6be47f7287c30c734c6af2118a765b8e1db17bde84af3a34c134561d84b")],
    ("linux", "x86_64"): [
        ("llama-b13171-bin-ubuntu-cuda-12.8-x64.tar.gz", "cf3216ad10c759152cefae78fd99ed06c3463a0fbe0ca90d03acf237cf666742"),
        ("cudart-llama-b13171-bin-ubuntu-cuda-12.8-x64.tar.gz", "ae71fc04fd352174d58f64280ffec8fef0b082e78abab54cf32b711581878699")],
}
SPLIT_DIR = MODELS_DIR / "llama.cpp-split"

_server = None


def split_args(vram_gb: float) -> list[str]:
    """llama-server's flags for a SPLIT_MODELS model; the experts' cache takes what's left of the
    GPU's memory after ~5 GB (the layers, the context and the display)."""
    cache = min(17000, max(0, int((vram_gb - 5) * 1024)))
    return ["--n-gpu-layers", "999", "--n-cpu-moe", "40", "--moe-cache-mib", str(cache), "--load-mode", "mmap",
            "--lazy-mode", "on", "-ot", "per_layer_token_embd=CPU", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0",
            "--cache-ram", "0", "-b", "2048", "-ub", "2048"]


def mac_args(ram_gb: float) -> list[str]:
    """The same on a Mac, whose GPU shares the RAM: no copies, only the n-gram table stays on the disk.
    macOS lets the GPU use about two thirds of 32 GB, barely more than the model: some layers' experts
    are then left to the processor. Not measured on a Mac yet."""
    return ["--n-gpu-layers", "999", *(["--n-cpu-moe", "8"] if ram_gb < 40 else []), "--load-mode", "mmap",
            "--lazy-mode", "on", "-ot", "per_layer_token_embd=CPU", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0",
            "--cache-ram", "0"]


def split_builds() -> list[tuple[str, str]]:
    return SPLIT_BUILDS.get((sys.platform, platform.machine()), [])


def split_ready() -> bool:
    stamp = SPLIT_DIR / "build.txt"
    return stamp.exists() and stamp.read_text() == SPLIT_RELEASE


def unpack(archive: Path, dest: Path) -> None:
    """A .tar.gz's files and links right in dest, without the folder they're in: the programs look for
    their libraries beside them."""
    with tarfile.open(archive) as tar:
        for m in tar.getmembers():
            if m.isfile() or (m.issym() and "/" not in m.linkname):
                m.name = Path(m.name).name
                tar.extract(m, dest, filter="data")


def fetch_split(progress=lambda done: None) -> None:
    """Downloads SPLIT_BUILDS' llama.cpp for this machine, when it isn't there. progress(bytes so far)."""
    builds = split_builds()
    if not builds or split_ready():
        return
    tmp = SPLIT_DIR.with_name(SPLIT_DIR.name + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    done = 0
    for name, sha in builds:
        archive, digest = tmp / name, hashlib.sha256()
        with urllib.request.urlopen(f"https://github.com/ggml-org/llama.cpp/releases/download/{SPLIT_RELEASE}/{name}", timeout=60) as r, \
                open(archive, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                progress(done)
        if digest.hexdigest() != sha:
            raise RuntimeError(f"{name}: the download is damaged (its SHA-256 doesn't match)")
        unpack(archive, tmp)
        archive.unlink()
    (tmp / "build.txt").write_text(SPLIT_RELEASE)
    shutil.rmtree(SPLIT_DIR, ignore_errors=True)
    tmp.rename(SPLIT_DIR)


def gguf_name(filename: str) -> tuple[str, str] | None:
    """(name without its part number, quantization) of a notes model's file; None for another file.
    Big models come in parts: "X-UD-IQ4_XS-00001-of-00002.gguf"."""
    m = re.search(r"^(.*?-((?:UD-)?I?Q\d\w*|BF16|F16|F32))(?:-\d{5}-of-\d{5})?\.gguf$", filename, re.I)
    return (m.group(1), m.group(2)) if m and "mmproj" not in filename.lower() else None


def is_quant(filename: str, quant: str) -> bool:
    """Is this file (or part) the quantization asked for?"""
    name = re.sub(r"-\d{5}-of-\d{5}(?=\.gguf$)", "", filename.lower())
    return name.endswith(f"{quant.lower()}.gguf") and "mmproj" not in name


def gguf_sizes(files) -> dict[str, int]:
    """Quantization → bytes of the models among these files: the sum of a model's parts, and nothing
    while some are missing (a download cut short). The same file in two snapshots counts once."""
    sizes = {f.name: f.stat().st_size for f in files if f.exists()}
    out: dict[str, int] = {}
    for name, size in sizes.items():
        part = re.search(r"-\d{5}-of-(\d{5})\.gguf$", name)
        if (n := gguf_name(name)) and not (part and sum(x.startswith(n[0] + "-") for x in sizes) < int(part[1])):
            out[n[1]] = out.get(n[1], 0) + size
    return out


def binary(cfg: Config, split: bool = False) -> str:
    """llama-server's path; `split`: the one for SPLIT_MODELS."""
    exe = "llama-server.exe" if sys.platform == "win32" else "llama-server"
    if split and not cfg.llama_server and split_builds():
        fetch_split()  # already there, unless this version of Hesper wants a newer one
        return str(SPLIT_DIR / exe)
    for c in (cfg.llama_server, str(MODELS_DIR / "llama.cpp" / exe), shutil.which(exe) or ""):
        if c and Path(c).exists():
            return c
    raise SystemExit(f"{exe} not found: put llama.cpp's release in {MODELS_DIR / 'llama.cpp'} or set llama_server")


def model_gb(model: str) -> float:
    """The notes model's size (GB), for how many of its layers fit on the GPU: its .gguf file once
    downloaded (a 9B is twice a 4B), else Qwen3.5 4B's."""
    files: list[Path] = []
    if model.lower().endswith(".gguf"):
        files = [Path(model)]
    elif ":" in model:
        repo, quant = model.split(":", 1)
        folder = MODELS_DIR / "gguf" / f"models--{repo.replace('/', '--')}"
        files = [f for f in folder.rglob("*.gguf") if is_quant(f.name, quant)]
    sizes: dict[str, int] = {}  # a model in parts: their sum
    for name, size in {f.name: f.stat().st_size for f in files if f.exists()}.items():
        key = (gguf_name(name) or (name, ""))[0]
        sizes[key] = sizes.get(key, 0) + size
    return max(sizes.values()) / 1e9 if sizes else MODEL_GB


def _downloaded() -> int:
    """Bytes in models/gguf, to see a download move."""
    total = 0
    for f in (MODELS_DIR / "gguf").rglob("*"):
        try:
            total += f.stat().st_size if f.is_file() else 0
        except OSError:  # renamed meanwhile
            pass
    return total


LOG_LIMIT = 5_000_000  # bytes


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _stops_with_us(proc: subprocess.Popen) -> None:
    """Windows: llama-server stops when this process does, however it ends. Killed (Hesper quits), it runs
    no atexit, and Hesper can't find llama-server to stop it: the venv's python.exe only starts the real
    Python, which goes with it at once. Left alone it would keep several GB of GPU memory. A job object
    whose only handle is ours: Windows closes it with us, which ends what's in the job."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", wintypes.DWORD),
                    ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t), ("processes", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t),
                    ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    limits = Extended()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    job = k.CreateJobObjectW(None, None)  # never closed by us: Windows does when this process ends
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))  # 9: extended limits
            and k.AssignProcessToJobObject(job, int(proc._handle))):
        print(f"   llama-server isn't tied to the engine (Windows error {ctypes.get_last_error()})", flush=True)


class LlamaServer:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.proc = None
        self.url = ""
        # Its address is on this PC only, but any web page open in a browser could send it requests:
        # it answers only to the engine, which made up this key (in the environment, not the command line)
        self.key = secrets.token_hex(16)

    def start(self, retry: bool = True) -> str:
        if self.proc and self.proc.poll() is None:
            return self.url
        port = _free_port()
        model = self.cfg.llm_model
        source = ["-m", model] if model.lower().endswith(".gguf") else ["-hf", model]
        split = device().kind in ("cuda", "mlx") and bool(SPLIT_MODELS.search(model))
        layers = 999 if split else device().gpu_layers(model_gb(model))
        program = binary(self.cfg, split)
        if not split:
            flags = ["--n-gpu-layers", str(layers)]
        else:
            flags = mac_args(ram_gb()) if device().kind == "mlx" else split_args(device().vram_gb)
        cmd = [program, *source, "--host", "127.0.0.1", "--port", str(port), "--ctx-size", str(CONTEXT),
               "--jinja", "--parallel", "1", *flags,
               "--no-mmproj"]  # -hf also fetches the vision part (~0.7 GB on the GPU): text only here
        env = {**os.environ, "LLAMA_CACHE": str(MODELS_DIR / "gguf"), "LLAMA_API_KEY": self.key}
        path = MODELS_DIR.parent / "llama-server.log"
        if path.exists() and path.stat().st_size > LOG_LIMIT:
            path.unlink(missing_ok=True)  # it only helps with the last few runs: don't let it grow forever
        window = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        with open(path, "ab") as log:  # the server keeps its own copy of the handle
            self.proc = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=window)
        _stops_with_us(self.proc)
        self.url = f"http://127.0.0.1:{port}"
        atexit.register(self.stop)
        print(f"   notes model: llama.cpp on {'the GPU' if layers else 'the CPU'} ({device().name or ('Metal' if layers else 'no NVIDIA GPU')})",
              flush=True)
        # The first start downloads the model, up to 32 GB: it may last as long as bytes keep coming
        limit, checked, size = 1800, time.monotonic(), _downloaded()
        deadline = checked + limit
        while time.monotonic() < deadline:
            if time.monotonic() - checked > 30:
                checked, now = time.monotonic(), _downloaded()
                if now != size:
                    deadline, size = checked + limit, now
            if self.proc.poll() is not None:
                if retry and "bind" in path.read_text(errors="ignore")[-2000:].lower():
                    self.proc = None  # the free port was taken in between: another one
                    return self.start(retry=False)
                if re.search(r"failed to allocate|out of memory|insufficient memory", path.read_text(errors="ignore")[-6000:], re.I):
                    from . import progress

                    progress.out_of_memory()
                    raise SystemExit("Not enough memory for the notes model — choose a smaller one in Settings → AI models.")
                raise SystemExit(f"llama-server stopped (exit {self.proc.returncode}): see {path}")
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=5) as r:
                    if r.status == 200:
                        return self.url
            except (urllib.error.URLError, OSError):
                pass
            time.sleep(1)
        raise SystemExit("llama-server didn't start: nothing happened for 30 minutes")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def post(self, path: str, body: dict, stream: bool = False):
        req = urllib.request.Request(self.start() + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        try:
            return urllib.request.urlopen(req, timeout=3600) if stream else json.load(urllib.request.urlopen(req, timeout=3600))
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")
            if "memory" in msg.lower() or "alloc" in msg.lower():
                raise MemoryError(msg) from e
            raise SystemExit(f"llama-server: {e.code} {msg[:500]}") from e

    def count_tokens(self, text: str) -> int:
        return len(self.post("/tokenize", {"content": text, "add_special": False})["tokens"])

    def count_lines(self, lines: list[str]) -> list[int]:
        """Tokens of each line, in one request (one per line took thousands on a long meeting)."""
        if not lines:
            return []
        tokens = self.post("/tokenize", {"content": "\n".join(lines), "add_special": False, "with_pieces": True})["tokens"]
        counts, i = [0] * len(lines), 0
        for t in tokens:
            piece = t.get("piece") if isinstance(t, dict) else None
            if piece is None:  # a server without pieces: count line by line
                return [self.count_tokens(x) for x in lines]
            if isinstance(piece, list):  # bytes that aren't text on their own
                piece = bytes(piece).decode(errors="ignore")
            if piece.strip("\n") or "\n" not in piece:
                counts[min(i, len(lines) - 1)] += 1
            i += piece.count("\n")
        return counts

    def yes_odds(self, messages: list[dict], yes, no) -> float | None:
        """log P(yes) − log P(no) for the answer's first token, from the server's top log-probabilities
        (the judge, summarize.judge_actions). The instructions at the start of the message are the same
        for the whole meeting: cache_prompt keeps them read."""
        import math

        body = {"messages": messages, "max_tokens": 1, "temperature": 0, "logprobs": True, "top_logprobs": 20,
                "chat_template_kwargs": {"enable_thinking": False}, "cache_prompt": True}
        try:
            top = self.post("/v1/chat/completions", body)["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
        except (KeyError, IndexError, TypeError):
            return None
        floor = min((t["logprob"] for t in top), default=-30.0) - 1  # not in the top 20: below the last one

        def mass(words) -> float:
            found = [t["logprob"] for t in top if t["token"] in words]
            return math.log(sum(math.exp(x) for x in found)) if found else floor
        return mass(set(yes)) - mass(set(no))

    def chat(self, messages: list[dict], max_tokens: int, temperature: float, prose: bool, on_token=None) -> str:
        """As LLM.chat's MLX path: no thinking, top-p 0.8, a mild repetition penalty for prose only."""
        body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature, "top_p": 0.8,
                "chat_template_kwargs": {"enable_thinking": False}, "cache_prompt": True, "stream": True}
        if prose:
            body |= {"repeat_penalty": 1.08, "repeat_last_n": 256}
        out, n = "", 0
        with self.post("/v1/chat/completions", body, stream=True) as r:
            for line in r:
                line = line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                delta = json.loads(line[5:])["choices"][0].get("delta", {}).get("content") or ""
                if delta:
                    out += delta
                    n += 1
                    if on_token:
                        on_token(n)
        return out


def server(cfg: Config) -> LlamaServer:
    global _server
    if _server is None or _server.cfg.llm_model != cfg.llm_model:
        if _server:
            _server.stop()
        _server = LlamaServer(cfg)
    return _server
