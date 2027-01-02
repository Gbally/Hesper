"""A Whisper checkpoint in Hugging Face Transformers format → the format mlx-whisper loads (what
Hesper runs on a Mac), in float16. For retrained turbo models (e.g. TheStageAI's
thewhisper-large-v3-turbo, CC BY 4.0). Word timing uses the checkpoint's own alignment heads
(generation_config.json), else turbo's (mlx-community/whisper-large-v3-turbo).

  PY="$HOME/Library/Application Support/Hesper/venv/bin/python"
  "$PY" eval/asr_bench/convert_whisper_hf.py TheStageAI/thewhisper-large-v3-turbo work/models/thewhisper-turbo-mlx
  "$PY" eval/asr_bench/convert_whisper_hf.py TheStageAI/thewhisper-large-v3-turbo work/models/thewhisper-turbo-mlx-8bit --bits 8

--bits 8 (or 4): the linear layers quantized in groups of 64, as mlx-whisper's own converter does
(the token embedding stays float16: it is also the output layer).
"""
import json
import re
import sys
from pathlib import Path

import mlx.core as mx
from huggingface_hub import snapshot_download
from mlx.utils import tree_unflatten

RENAME = [
    (r"^model\.encoder\.layer_norm\.", "encoder.ln_post."),
    (r"^model\.decoder\.layer_norm\.", "decoder.ln."),
    (r"^model\.decoder\.embed_tokens\.", "decoder.token_embedding."),
    (r"^model\.decoder\.embed_positions\.weight$", "decoder.positional_embedding"),
    (r"^model\.(encoder|decoder)\.layers\.(\d+)\.", r"\1.blocks.\2."),
    (r"^model\.encoder\.conv", "encoder.conv"),
    (r"\.self_attn_layer_norm\.", ".attn_ln."),
    (r"\.encoder_attn_layer_norm\.", ".cross_attn_ln."),
    (r"\.final_layer_norm\.", ".mlp_ln."),
    (r"\.self_attn\.", ".attn."),
    (r"\.encoder_attn\.", ".cross_attn."),
    (r"\.q_proj\.", ".query."), (r"\.k_proj\.", ".key."), (r"\.v_proj\.", ".value."), (r"\.out_proj\.", ".out."),
    (r"\.fc1\.", ".mlp1."), (r"\.fc2\.", ".mlp2."),
]
SKIP = ("model.encoder.embed_positions.weight", "proj_out.weight")  # sinusoids in MLX; tied to the embedding


def main(src: str, dest: str, bits: int = 0):
    folder = Path(snapshot_download(src, allow_patterns=["config.json", "generation_config.json", "*.safetensors"],
                                    ignore_patterns=["free/*"]))
    hf = json.loads((folder / "config.json").read_text())
    weights = {}
    for f in sorted(folder.glob("*.safetensors")):
        for k, v in mx.load(str(f)).items():
            if k in SKIP:
                continue
            name = k
            for pat, rep in RENAME:
                name = re.sub(pat, rep, name)
            if re.fullmatch(r"encoder\.conv[12]\.weight", name):
                v = v.transpose(0, 2, 1)  # PyTorch (out, in, k) → MLX (out, k, in)
            weights[name] = v.astype(mx.float16)
    turbo = Path(snapshot_download("mlx-community/whisper-large-v3-turbo"))
    reference = mx.load(str(turbo / "weights.safetensors"))
    generation = folder / "generation_config.json"
    heads = json.loads(generation.read_text()).get("alignment_heads") if generation.exists() else None
    weights["alignment_heads"] = mx.array(heads, dtype=reference["alignment_heads"].dtype) if heads else reference["alignment_heads"]
    print("alignment heads:", "the checkpoint's" if heads else "turbo's", weights["alignment_heads"].tolist())
    missing = set(reference) - set(weights)
    extra = set(weights) - set(reference)
    wrong = [k for k in reference if k in weights and reference[k].shape != weights[k].shape]
    if missing or extra or wrong:
        raise SystemExit(f"names don't match turbo's: missing {sorted(missing)[:5]}, extra {sorted(extra)[:5]}, shapes {wrong[:5]}")
    config = {"n_mels": hf["num_mel_bins"], "n_audio_ctx": hf["max_source_positions"], "n_audio_state": hf["d_model"],
              "n_audio_head": hf["encoder_attention_heads"], "n_audio_layer": hf["encoder_layers"],
              "n_vocab": hf["vocab_size"], "n_text_ctx": hf["max_target_positions"], "n_text_state": hf["d_model"],
              "n_text_head": hf["decoder_attention_heads"], "n_text_layer": hf["decoder_layers"], "model_type": "whisper"}
    if bits:
        import mlx.nn as nn
        from mlx.utils import tree_flatten
        from mlx_whisper import whisper
        model = whisper.Whisper(whisper.ModelDimensions(**{k: v for k, v in config.items() if k != "model_type"}), mx.float16)
        model.update(tree_unflatten(list(weights.items())))
        nn.quantize(model, 64, bits, class_predicate=lambda _, m: isinstance(m, nn.Linear) and m.weight.shape[1] % 64 == 0)
        weights = dict(tree_flatten(model.parameters()))
        config["quantization"] = {"group_size": 64, "bits": bits}
    out = Path(dest)
    out.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(out / "weights.safetensors"), weights)
    (out / "config.json").write_text(json.dumps(config, indent=4))
    print(f"{len(weights)} tensors → {out} ({config})")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[sys.argv.index("--bits") + 1]) if "--bits" in sys.argv else 0)
