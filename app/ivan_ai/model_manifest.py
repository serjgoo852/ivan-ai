"""Pinned, evidence-backed local model download manifest.

Only Gemma 3 4B IT Q4_K_M is offered as the active local model.
No download occurs by importing this module.
"""
from __future__ import annotations

from .model_assets import ModelAssetSpec


HUGGING_FACE_DOWNLOAD_HOSTS = (
    "huggingface.co",
    "cas-server.xethub.hf.co",
    "cas-bridge.xethub.hf.co",
    "cas-server.xethub-eu.hf.co",
    "transfer.xethub.hf.co",
    "transfer.xethub-eu.hf.co",
    "us.aws.cdn.hf.co",
    "us.gcp.cdn.hf.co",
    "cdn-lfs-us-1.hf.co",
    "cdn-lfs-eu-1.hf.co",
)

GEMMA3_4B_IT_Q4_K_M = ModelAssetSpec(
    filename="google_gemma-3-4b-it-Q4_K_M.gguf",
    size_bytes=2489758112,
    sha256="4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94",
    license_id="Gemma Terms of Use",
    source_url=(
        "https://huggingface.co/bartowski/google_gemma-3-4b-it-GGUF/"
        "resolve/aacc4e309559a829f07b79687968a3a4b003b212/"
        "google_gemma-3-4b-it-Q4_K_M.gguf"
    ),
    allowed_hosts=HUGGING_FACE_DOWNLOAD_HOSTS,
    license_url="https://gemma.ai/resources/terms/",
    use_policy_url="https://gemma.ai/resources/prohibited_use_policy/",
    recommended_context_size=16384,
    chat_template_family="gemma3",
)

MODEL_CANDIDATES = {
    "gemma-3-4b-it-q4_k_m": GEMMA3_4B_IT_Q4_K_M,
}
