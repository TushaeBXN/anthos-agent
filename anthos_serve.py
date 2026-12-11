#!/usr/bin/env python3
"""
anthos_serve.py — OpenAI-compatible API server for the Anthos Qwen LoRA model.

Serves the Anthos model (Qwen2.5-1.5B + LoRA) as an OpenAI-compatible
`/v1/chat/completions` endpoint with input/output guardrails, SSE streaming,
and Qwen `<tool_call>` parsing.

Two deployment modes:
  - Local (CPU):  python anthos_serve.py --local
  - Remote (GPU): python anthos_serve.py --remote (bfloat16, CUDA)

Environment variables:
  ANTHOS_CHECKPOINT    Path to LoRA checkpoint (default: auto-detect)
  ANTHOS_DEVICE        "cpu" or "cuda" (default: auto)
  ANTHOS_PORT          Server port (default: 8321)
  ANTHOS_API_KEY       Optional API key for authentication
"""

from __future__ import annotations

import argparse
import hmac
import json
import logging
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterator, Optional

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [anthos-serve] %(message)s",
)
log = logging.getLogger(__name__)

# Lazy-loaded globals
_model: Any = None
_tokenizer: Any = None
_device: Optional[str] = None
_guardrails: Any = None

DEFAULT_PORT = 8321
DEFAULT_MODEL_ID = "anthos-qwen-1.5b"
DEFAULT_BASE_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"

_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)

CANDIDATE_CHECKPOINT_PATHS = [
    Path.home() / ".anthos" / "checkpoints" / "anthos-qwen-lora" / "final",
    Path.home() / "anthos" / "checkpoints" / "anthos-qwen-lora" / "final",
    Path("checkpoints") / "anthos-qwen-lora" / "final",
]


def _find_checkpoint() -> Optional[Path]:
    env = os.getenv("ANTHOS_CHECKPOINT", "").strip()
    if env:
        p = Path(env)
        if p.exists():
            return p
        log.warning("ANTHOS_CHECKPOINT=%s does not exist", env)

    for candidate in CANDIDATE_CHECKPOINT_PATHS:
        if candidate.exists() and (candidate / "adapter_config.json").exists():
            return candidate
    return None


def _load_model(checkpoint: str | Path | None = None, device: str = "cpu") -> None:
    global _model, _tokenizer, _device
    if _model is not None:
        return

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    resolved = Path(checkpoint) if checkpoint else _find_checkpoint()
    if not resolved or not resolved.exists():
        log.error(
            "No Anthos checkpoint found. Set ANTHOS_CHECKPOINT or place "
            "checkpoints at one of: %s",
            [str(p) for p in CANDIDATE_CHECKPOINT_PATHS],
        )
        sys.exit(1)

    _device = device
    dtype = torch.bfloat16 if device == "cuda" else torch.float32

    log.info("Loading tokenizer from %s", resolved)
    _tokenizer = AutoTokenizer.from_pretrained(
        str(resolved), trust_remote_code=True
    )
    _tokenizer.pad_token = _tokenizer.eos_token

    log.info("Loading base model %s (dtype=%s, device=%s)", DEFAULT_BASE_MODEL, dtype, device)
    base = AutoModelForCausalLM.from_pretrained(
        DEFAULT_BASE_MODEL,
        torch_dtype=dtype,
        device_map=device,
        trust_remote_code=True,
    )

    log.info("Loading LoRA adapters from %s", resolved)
    _model = PeftModel.from_pretrained(base, str(resolved))
    _model.eval()
    log.info("Model loaded successfully on %s", device)


def _get_guardrails():
    global _guardrails
    if _guardrails is None:
        from anthos_guardrails import GuardrailSystem

        _guardrails = GuardrailSystem()
        log.info("Anthos guardrails loaded (PII redaction, HAP filter, jailbreak defense)")
    return _guardrails


def _apply_chat_template(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> str:
    kwargs: dict[str, Any] = {
        "tokenize": False,
        "add_generation_prompt": True,
    }
    if tools:
        try:
            return _tokenizer.apply_chat_template(messages, tools=tools, **kwargs)
        except TypeError:
            log.debug("Tokenizer chat_template does not accept tools kwarg; falling back")
    return _tokenizer.apply_chat_template(messages, **kwargs)


def _extract_tool_calls(reply: str) -> tuple[str, list[dict[str, Any]]]:
    """Parse Qwen `<tool_call>{...}</tool_call>` blocks into OpenAI tool_calls."""
    tool_calls: list[dict[str, Any]] = []
    matches = list(_TOOL_CALL_RE.finditer(reply))
    if not matches:
        return reply, tool_calls

    for match in matches:
        raw_json = match.group(1)
        try:
            payload = json.loads(raw_json)
        except json.JSONDecodeError:
            continue
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        args = payload.get("arguments", {})
        if not isinstance(args, str):
            args = json.dumps(args)
        tool_calls.append(
            {
                "id": f"call_{uuid.uuid4().hex[:12]}",
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": args,
                },
            }
        )

    if not tool_calls:
        return reply, []

    cleaned_text = _TOOL_CALL_RE.sub("", reply).strip()
    return cleaned_text, tool_calls


def _blocked_response(content: str, layer: str, *, prompt_tokens: int = 0, completion_tokens: int = 0) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-anthos-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": DEFAULT_MODEL_ID,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "content_filter",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
        "guardrail": {"status": "BLOCKED", "layer": layer},
    }


def _generate(messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
    """Run chat completion and return an OpenAI-compatible response."""
    import torch

    guardrails = _get_guardrails()

    max_tokens = kwargs.get("max_tokens", 512)
    temperature = kwargs.get("temperature", 0.7)
    top_p = kwargs.get("top_p", 0.9)
    top_k = kwargs.get("top_k", 40)
    tools = kwargs.get("tools")

    input_safe, sanitized_messages, err_msg = guardrails.verify_messages(messages)
    if not input_safe:
        log.warning("Input blocked by guardrails")
        return _blocked_response(err_msg or guardrails.config.safety_block_message, "input")

    text = _apply_chat_template(sanitized_messages, tools=tools)
    inputs = _tokenizer(text, return_tensors="pt")
    if _device == "cuda":
        inputs = {k: v.cuda() for k, v in inputs.items()}

    prompt_tokens = inputs["input_ids"].shape[1]
    t0 = time.time()

    with torch.no_grad():
        output = _model.generate(
            **inputs,
            max_new_tokens=max_tokens,
            temperature=max(temperature, 0.01),
            top_k=top_k,
            top_p=top_p,
            repetition_penalty=1.2,
            do_sample=temperature > 0,
            pad_token_id=_tokenizer.eos_token_id,
        )

    elapsed = time.time() - t0
    new_tokens = output[0][prompt_tokens:]
    completion_tokens = len(new_tokens)
    reply = _tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
    tok_per_s = completion_tokens / elapsed if elapsed > 0 else 0

    log.info(
        "Generated %d tokens in %.2fs (%.1f tok/s)",
        completion_tokens,
        elapsed,
        tok_per_s,
    )

    output_safe, sanitized_reply = guardrails.verify_output(reply)
    if not output_safe:
        log.warning("Output blocked by guardrails")
        return _blocked_response(
            sanitized_reply,
            "output",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    cleaned_content, tool_calls = _extract_tool_calls(sanitized_reply)
    message_payload: dict[str, Any] = {"role": "assistant", "content": cleaned_content or None}
    if not tool_calls:
        message_payload["content"] = sanitized_reply
    else:
        message_payload["tool_calls"] = tool_calls

    return {
        "id": f"chatcmpl-anthos-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": DEFAULT_MODEL_ID,
        "choices": [
            {
                "index": 0,
                "message": message_payload,
                "finish_reason": "tool_calls" if tool_calls else "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
        "guardrail": {"status": "PASS"},
    }


def _sse_event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def _stream_generate(messages: list[dict[str, Any]], **kwargs: Any) -> Iterator[str]:
    """Stream OpenAI-compatible SSE chunks for `/v1/chat/completions`."""
    completion_id = f"chatcmpl-anthos-{uuid.uuid4().hex[:12]}"
    created = int(time.time())
    guardrails = _get_guardrails()

    input_safe, sanitized_messages, err_msg = guardrails.verify_messages(messages)
    if not input_safe:
        yield _sse_event(
            {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": DEFAULT_MODEL_ID,
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant", "content": err_msg or guardrails.config.safety_block_message},
                        "finish_reason": "content_filter",
                    }
                ],
            }
        )
        yield "data: [DONE]\n\n"
        return

    try:
        import torch
        from transformers import TextIteratorStreamer
    except ImportError:
        result = _generate(sanitized_messages, **kwargs)
        choice = result["choices"][0]
        msg = choice["message"]
        delta: dict[str, Any] = {"role": "assistant"}
        if msg.get("content") is not None:
            delta["content"] = msg["content"]
        if msg.get("tool_calls"):
            delta["tool_calls"] = [
                {"index": i, **tc} for i, tc in enumerate(msg["tool_calls"])
            ]
        yield _sse_event(
            {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": DEFAULT_MODEL_ID,
                "choices": [{"index": 0, "delta": delta, "finish_reason": choice["finish_reason"]}],
            }
        )
        yield "data: [DONE]\n\n"
        return

    max_tokens = kwargs.get("max_tokens", 512)
    temperature = kwargs.get("temperature", 0.7)
    top_p = kwargs.get("top_p", 0.9)
    top_k = kwargs.get("top_k", 40)
    tools = kwargs.get("tools")

    text = _apply_chat_template(sanitized_messages, tools=tools)
    inputs = _tokenizer(text, return_tensors="pt")
    if _device == "cuda":
        inputs = {k: v.cuda() for k, v in inputs.items()}

    streamer = TextIteratorStreamer(_tokenizer, skip_prompt=True, skip_special_tokens=True)
    gen_kwargs = {
        **inputs,
        "max_new_tokens": max_tokens,
        "temperature": max(temperature, 0.01),
        "top_k": top_k,
        "top_p": top_p,
        "repetition_penalty": 1.2,
        "do_sample": temperature > 0,
        "pad_token_id": _tokenizer.eos_token_id,
        "streamer": streamer,
    }

    def _run():
        with torch.no_grad():
            _model.generate(**gen_kwargs)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    yield _sse_event(
        {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": DEFAULT_MODEL_ID,
            "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
        }
    )

    accumulated: list[str] = []
    for chunk in streamer:
        if not chunk:
            continue
        accumulated.append(chunk)
        # Check accumulated text if buffer contains potential unsafe content before streaming raw
        full_so_far = "".join(accumulated)
        output_safe, sanitized_chunk = guardrails.verify_output(chunk)
        if not output_safe or not guardrails.verify_output(full_so_far)[0]:
            yield _sse_event(
                {
                    "id": completion_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": DEFAULT_MODEL_ID,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": f"\n\n{guardrails.config.output_block_message}"},
                            "finish_reason": "content_filter",
                        }
                    ],
                }
            )
            yield "data: [DONE]\n\n"
            return

        yield _sse_event(
            {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": DEFAULT_MODEL_ID,
                "choices": [{"index": 0, "delta": {"content": sanitized_chunk}, "finish_reason": None}],
            }
        )

    thread.join(timeout=5.0)
    yield _sse_event(
        {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": DEFAULT_MODEL_ID,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        }
    )
    yield "data: [DONE]\n\n"


def _build_app(api_key: str | None = None):
    """Build the FastAPI app with OpenAI-compatible endpoints."""
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import JSONResponse, StreamingResponse

    app = FastAPI(title="Anthos Model Server", version="0.2.0")

    def _check_auth(request: Request) -> None:
        if not api_key:
            return
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing Bearer token")
        if not hmac.compare_digest(auth[7:], api_key):
            raise HTTPException(status_code=401, detail="Invalid API key")

    @app.get("/v1/models")
    async def list_models(request: Request):
        _check_auth(request)
        return {
            "object": "list",
            "data": [
                {
                    "id": DEFAULT_MODEL_ID,
                    "object": "model",
                    "created": 1719000000,
                    "owned_by": "anthos-intelligence",
                }
            ],
        }

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request):
        _check_auth(request)
        body = await request.json()

        messages = body.get("messages", [])
        if not messages:
            raise HTTPException(status_code=400, detail="messages is required")

        gen_kwargs = {
            "max_tokens": body.get("max_tokens", 512),
            "temperature": body.get("temperature", 0.7),
            "top_p": body.get("top_p", 0.9),
            "top_k": body.get("top_k", 40),
            "tools": body.get("tools"),
        }

        if body.get("stream"):
            return StreamingResponse(
                _stream_generate(messages, **gen_kwargs),
                media_type="text/event-stream",
            )

        result = _generate(messages, **gen_kwargs)
        return JSONResponse(content=result)

    @app.get("/health")
    async def health():
        return {"status": "ok", "model_loaded": _model is not None}

    @app.get("/v1/guardrails")
    async def guardrails_status(request: Request):
        _check_auth(request)
        g = _get_guardrails()
        return {
            "enabled": True,
            "layers": {
                "pii_redaction": g.config.enable_pii_redaction,
                "secret_redaction": g.config.enable_secret_redaction,
                "hap_filter": g.config.enable_hap_filter,
                "race_ethnicity_filter": g.config.enable_race_ethnicity_filter,
                "jailbreak_defense": g.config.enable_jailbreak_defense,
            },
        }

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Anthos Model Server")
    parser.add_argument(
        "--checkpoint",
        type=str,
        default=None,
        help="Path to LoRA checkpoint directory",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("ANTHOS_PORT", str(DEFAULT_PORT))),
        help=f"Server port (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--device",
        type=str,
        default=os.getenv("ANTHOS_DEVICE", "auto"),
        help="Device: cpu, cuda, or auto (default: auto)",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--remote",
        action="store_true",
        help="GPU mode — uses bfloat16 and CUDA",
    )
    mode_group.add_argument(
        "--local",
        action="store_true",
        help="CPU mode (default)",
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default=os.getenv("ANTHOS_API_KEY"),
        help="Optional API key for authentication",
    )
    args = parser.parse_args()

    device = args.device
    if device == "auto":
        import torch

        device = "cuda" if (args.remote and torch.cuda.is_available()) else "cpu"

    log.info("Starting Anthos Model Server on port %d (device=%s)", args.port, device)
    _load_model(checkpoint=args.checkpoint, device=device)

    app = _build_app(api_key=args.api_key)

    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=args.port)


if __name__ == "__main__":
    main()
