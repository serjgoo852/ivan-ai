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

QWEN3_06B_Q4_0 = ModelAssetSpec(
    filename="Qwen3-0.6B-Q4_0.gguf",
    size_bytes=428970080,
    sha256="da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4",
    license_id="Apache-2.0",
    source_url=(
        "https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF/"
        "resolve/a41486f827d17edd055fe6b3b0ba3f8d427c0519/Qwen3-0.6B-Q4_0.gguf"
    ),
    allowed_hosts=HUGGING_FACE_DOWNLOAD_HOSTS,
)

QWEN3_17B_Q4_K_M = ModelAssetSpec(
    filename="Qwen3-1.7B-Q4_K_M.gguf",
    size_bytes=1282439264,
    sha256="d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5",
    license_id="Apache-2.0",
    source_url=(
        "https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF/"
        "resolve/daeb8e2d528a760970442092f6bf1e55c3b659eb/Qwen3-1.7B-Q4_K_M.gguf"
    ),
    allowed_hosts=HUGGING_FACE_DOWNLOAD_HOSTS,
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
    "qwen3-0.6b-q4_0": QWEN3_06B_Q4_0,
    "qwen3-1.7b-q4_k_m": QWEN3_17B_Q4_K_M,
    "qwen3-4b-q4_k_m": QWEN3_4B_Q4_K_M,
}
