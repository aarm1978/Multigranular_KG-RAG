"""Fail-closed evidence checks for the isolated Standard compatibility smoke."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import time
from uuid import uuid4

import httpx

STAGES = ("initial", "gleaning", "summary")
PARAMETERS = dict(model="gpt-6.1-sol", reasoning_effort="medium", service_tier="flex")
ENDPOINT = "https://api.openai.com/v1/chat/completions"


class Stop(Exception):
    """Bounded failure category for the terminal report."""


def require(ok: object, reason: str) -> None:
    """Stop on ambiguous or invalid evidence."""
    if not ok:
        raise Stop(reason)


def save(path: Path, value: object) -> None:
    """Never replace a previous receipt."""
    with path.open("xb") as stream:
        stream.write(
            value if isinstance(value, bytes) else json.dumps(value, allow_nan=False).encode() + b"\n"
        )
        if path.name.endswith((".dispatch.json", ".receipt.json")):
            stream.flush()
            os.fsync(stream.fileno())


def validate(raw: dict, receipt: dict, *, tier: str = "flex") -> str:
    """Validate the original HTTP completion before GraphRAG consumes or caches it."""
    require(isinstance(raw, dict), "invalid_response")
    usage = raw.get("usage")
    receipt.update(
        response_id=raw.get("id"),
        model=raw.get("model"),
        service_tier=raw.get("service_tier"),
        usage=usage,
    )
    require(tier in ("flex", "default") and raw.get("service_tier") == tier, "unverified_tier")
    require(
        not raw.get("error")
        and raw.get("object") == "chat.completion"
        and isinstance(raw.get("id"), str)
        and raw["id"].strip()
        and raw.get("model") == PARAMETERS["model"],
        "invalid_response",
    )
    choices = raw.get("choices")
    require(
        isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict),
        "invalid_choices",
    )
    choice = choices[0]
    receipt["finish_reason"] = choice.get("finish_reason")
    require(choice.get("finish_reason") != "length", "truncated")
    require(choice.get("finish_reason") == "stop" and choice.get("index") == 0, "incomplete")
    msg = choice.get("message")
    require(
        isinstance(msg, dict)
        and msg.get("role") == "assistant"
        and not msg.get("refusal")
        and not msg.get("tool_calls")
        and not msg.get("function_call")
        and isinstance(msg.get("content"), str)
        and msg["content"].strip(),
        "invalid_content",
    )
    require(
        isinstance(usage, dict)
        and all(
            type(usage.get(k)) is int and usage[k] >= 0
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        )
        and usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]
        and min(usage["prompt_tokens"], usage["completion_tokens"]) > 0,
        "invalid_usage",
    )
    reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
    receipt["reasoning_tokens"] = reasoning
    require(
        reasoning is None or type(reasoning) is int and 0 <= reasoning <= usage["completion_tokens"],
        "invalid_usage",
    )
    return msg["content"]


class Guard(httpx.AsyncBaseTransport):
    """One ordered sequence, with a durable dispatch marker before each HTTP attempt."""

    def __init__(self, folder: Path, inner: httpx.AsyncBaseTransport, *, summary_only: bool = False):
        """Start a clean single-use transport."""
        self.folder, self.inner = folder, inner
        self.contents = []
        self.ids = set()
        self.request_ids = set()
        self.failure = None
        self.busy = False
        self.extracted = False
        self.summary_only = summary_only

    async def aclose(self):
        """Release the underlying transport."""
        await self.inner.aclose()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Block retries, unexpected requests and non-Flex responses at the wire boundary."""
        return await self.send_attempt(request)

    def record(self, path, value):
        """Persist one evidence component using the transport's storage contract."""
        save(path, value)

    async def send_attempt(self, request, *, attempt=None, on_rejection=None, routing=None):
        """Validate and persist one physical exchange, with optional pilot capacity classification."""
        n = len(self.contents) + (2 if self.summary_only else 0)
        require(
            not self.failure
            and not self.busy
            and n < 3
            and (n != 2 or self.extracted or self.summary_only),
            "unexpected_dispatch",
        )
        self.busy = True
        stage = STAGES[n]
        receipt = dict(stage=stage, client_request_id=str(uuid4()))
        tier = "flex"
        if routing is not None:
            receipt.update(routing)
            tier = routing["requested_tier"]
            require(tier in ("flex", "default"), "invalid_tier")
        if attempt is not None:
            receipt["attempt"] = attempt
            stage = f"{stage}-{attempt:02d}"
        start = time.monotonic()
        try:
            body = json.loads(request.content)
            messages = body.pop("messages")
            require(
                request.method == "POST"
                and str(request.url) == ENDPOINT
                and body == dict(PARAMETERS, service_tier=tier),
                "request_drift",
            )
            require(
                [m["role"] for m in messages] == (["user", "assistant", "user"] if n == 1 else ["user"]),
                "history",
            )
            if n == 0:
                self.first = messages[0]
            if n == 1:
                require(
                    messages[0] == self.first and messages[1]["content"] == self.contents[0], "history"
                )
            request.headers["X-Client-Request-Id"] = receipt["client_request_id"]
            receipt["request_sha256"] = sha256(request.content).hexdigest()
            self.record(self.folder / f"{stage}.request.json", request.content)
            self.record(self.folder / f"{stage}.dispatch.json", dict(receipt, started_ns=time.time_ns()))
            response = await self.inner.handle_async_request(request)
            receipt.update(status=response.status_code, request_id=response.headers.get("x-request-id"))
            raw = await response.aread()
            receipt["response_sha256"] = sha256(raw).hexdigest()
            self.record(self.folder / f"{stage}.response.bin", raw)
            if response.status_code != 200 and on_rejection is not None:
                require(receipt["request_id"] not in self.request_ids, "ambiguous_id")
                if on_rejection(response, raw, receipt):
                    self.request_ids.add(receipt["request_id"])
                    return response
            require(response.status_code == 200, "http_error")
            content = validate(json.loads(raw), receipt, tier=tier)
            require(
                receipt["request_id"]
                and receipt["request_id"] not in self.request_ids
                and receipt["response_id"] not in self.ids,
                "ambiguous_id",
            )
            if n < 2:
                self.check_extraction(content)
            self.ids.add(receipt["response_id"])
            self.request_ids.add(receipt["request_id"])
            self.contents.append(content)
            return response
        except Exception as exc:
            self.failure = str(exc) if isinstance(exc, Stop) else type(exc).__name__
            receipt["failure"] = self.failure
            raise
        finally:
            receipt["elapsed_ms"] = round((time.monotonic() - start) * 1000, 3)
            self.record(self.folder / f"{stage}.receipt.json", receipt)
            self.busy = False

    def check_extraction(self, content: str) -> None:
        """Use the native parser as a diagnostic. Only an explicit completion marker proves zero yield."""
        from graphrag.index.operations.extract_graph.graph_extractor import (
            COMPLETION_DELIMITER,
            RECORD_DELIMITER,
            TUPLE_DELIMITER,
        )

        if content.strip() == COMPLETION_DELIMITER:
            return
        frames = self.parser(content, "smoke", TUPLE_DELIMITER, RECORD_DELIMITER)
        require(any(not f.empty for f in frames), "ambiguous_extraction")
