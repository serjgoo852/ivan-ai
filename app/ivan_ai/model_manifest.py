"""Pinned, evidence-backed local model download manifest.

These entries are candidates for an explicit user choice, not a default model.
No download occurs by importing this module.
"""
from __future__ import annotations

from .model_assets import ModelAssetSpec


HUGGING_FACE_DOWNLOAD_HOSTS = (
    "huggingface.co",
    "cas-server.xethub.hf.co",
    "cas-server.xethub-eu.hf.co",
    "transfer.xethub.hf.co",
    "transfer.xethub-eu.hf.co",
    "us.aws.cdn.hf.co",
    "us.gcp.cdn.hf.co",
    "cdn-lfs-us-1.hf.co",
    "cdn-lfs-eu-1.hf.co",
)

QWEN3_4B_Q4_K_M = ModelAssetSpec(
    filename="Qwen3-4B-Q4_K_M.gguf",
    size_bytes=2497280256,
    sha256="7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
    license_id="Apache-2.0",
    source_url=(
        "https://huggingface.co/Qwen/Qwen3-4B-GGUF/"
        "resolve/a9a60d009fa7ff9606305047c2bf77ac25dbec49/Qwen3-4B-Q4_K_M.gguf"
    ),
    allowed_hosts=HUGGING_FACE_DOWNLOAD_HOSTS,
)

MODEL_CANDIDATES = {
    "qwen3-4b-q4_k_m": QWEN3_4B_Q4_K_M,
}
