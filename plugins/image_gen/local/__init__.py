"""100% local image generation backend for Anthos Agent.

Supports two zero-API-key local paths on macOS / Linux:
1. ``mflux-generate`` (Apple Silicon MLX Flux, e.g. ``uv tool install mflux``)
2. Local Draw Things / Automatic1111 / Forge HTTP API
   (``LOCAL_IMAGE_GEN_URL``, default ``http://127.0.0.1:7860/sdapi/v1/txt2img``)

Generated PNGs are saved under ``$ANTHOS_HOME/cache/images/`` so Anthos Desktop
renders them inline with zero cloud calls.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent.image_gen_provider import (
    DEFAULT_ASPECT_RATIO,
    ImageGenProvider,
    error_response,
    resolve_aspect_ratio,
    save_b64_image,
    success_response,
)

DEFAULT_MODEL = "local-flux-schnell"

_ASPECT_TO_DIMS: Dict[str, tuple[int, int]] = {
    "1:1": (512, 512),
    "16:9": (768, 448),
    "9:16": (448, 768),
    "4:3": (640, 480),
    "3:4": (480, 640),
}


def _find_mflux_bin() -> Optional[str]:
    found = shutil.which("mflux-generate")
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / "mflux-generate"
    return str(candidate) if candidate.is_file() else None


def _cache_images_dir() -> Path:
    anthos_home = os.environ.get("ANTHOS_HOME") or os.path.expanduser("~/.anthos")
    d = Path(anthos_home) / "cache" / "images"
    d.mkdir(parents=True, exist_ok=True)
    return d


class LocalImageGenProvider(ImageGenProvider):
    name = "local"
    display_name = "Local (MLX Flux / Draw Things)"

    def is_available(self) -> bool:
        return bool(_find_mflux_bin() or os.environ.get("LOCAL_IMAGE_GEN_URL"))

    def list_models(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": DEFAULT_MODEL,
                "display": "Local Flux Schnell (4-bit MLX / SD API)",
                "speed": "~10-20s",
                "strengths": "100% local, $0/mo, zero cloud API keys",
            }
        ]

    def generate(
        self,
        prompt: str,
        *,
        aspect_ratio: Optional[str] = None,
        model: Optional[str] = None,
        reference_images: Optional[List[str]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        aspect = resolve_aspect_ratio(aspect_ratio or DEFAULT_ASPECT_RATIO)
        width, height = _ASPECT_TO_DIMS.get(aspect, (1024, 1024))
        model_id = model or DEFAULT_MODEL

        # Path 1: Local HTTP API (Draw Things / Automatic1111 / Forge)
        api_url = (os.environ.get("LOCAL_IMAGE_GEN_URL") or "").strip()
        if api_url:
            try:
                endpoint = api_url.rstrip("/")
                if not endpoint.endswith("/txt2img"):
                    endpoint = f"{endpoint}/sdapi/v1/txt2img"
                payload = json.dumps({
                    "prompt": prompt,
                    "width": width,
                    "height": height,
                    "steps": int(os.environ.get("LOCAL_IMAGE_GEN_STEPS", "4")),
                }).encode("utf-8")
                req = urllib.request.Request(
                    endpoint,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=180) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                images = data.get("images") or []
                if not images:
                    return error_response(
                        error="Local image API returned no images",
                        error_type="empty_response",
                        provider="local",
                        model=model_id,
                        prompt=prompt,
                        aspect_ratio=aspect,
                    )
                saved = save_b64_image(images[0], prefix="local_sd")
                return success_response(
                    image=str(saved),
                    model=model_id,
                    prompt=prompt,
                    aspect_ratio=aspect,
                    provider="local",
                    modality="text-to-image",
                )
            except Exception as exc:
                return error_response(
                    error=f"Local image API error: {exc}",
                    error_type="api_error",
                    provider="local",
                    model=model_id,
                    prompt=prompt,
                    aspect_ratio=aspect,
                )

        # Path 2: Apple Silicon MLX mflux-generate
        mflux_bin = _find_mflux_bin()
        if mflux_bin:
            out_path = _cache_images_dir() / f"local_flux_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
            cmd = [
                mflux_bin,
                "--model", os.environ.get("MFLUX_MODEL", "schnell"),
                "--quantize", os.environ.get("MFLUX_QUANTIZE", "4"),
                "--steps", os.environ.get("MFLUX_STEPS", "2"),
                "--width", str(width),
                "--height", str(height),
                "--prompt", prompt,
                "--output", str(out_path),
            ]
            try:
                env = os.environ.copy()
                env.setdefault("HF_HOME", str(Path.home() / ".anthos" / "cache" / "hf"))
                proc = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
                if proc.returncode != 0 or not out_path.exists():
                    return error_response(
                        error=(proc.stderr or proc.stdout or "mflux-generate failed").strip()[:400],
                        error_type="subprocess_error",
                        provider="local",
                        model=model_id,
                        prompt=prompt,
                        aspect_ratio=aspect,
                    )
                return success_response(
                    image=str(out_path),
                    model=model_id,
                    prompt=prompt,
                    aspect_ratio=aspect,
                    provider="local",
                    modality="text-to-image",
                )
            except Exception as exc:
                return error_response(
                    error=f"mflux-generate error: {exc}",
                    error_type="subprocess_error",
                    provider="local",
                    model=model_id,
                    prompt=prompt,
                    aspect_ratio=aspect,
                )

        return error_response(
            error=(
                "No local image generator found. Install Apple Silicon Flux via "
                "`uv tool install mflux` or set LOCAL_IMAGE_GEN_URL (e.g. Draw Things / SD WebUI)."
            ),
            error_type="not_configured",
            provider="local",
            model=model_id,
            prompt=prompt,
            aspect_ratio=aspect,
        )


def register(ctx) -> None:
    """Plugin entry point — register LocalImageGenProvider."""
    ctx.register_image_gen_provider(LocalImageGenProvider())
