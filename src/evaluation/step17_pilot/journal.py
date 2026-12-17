"""Occurrence-scoped HTTP receipts with explicit restart and no uncertain redispatch."""
import asyncio
from collections import Counter, defaultdict
from contextvars import ContextVar
from hashlib import sha256
import json
from pathlib import Path

import httpx

from src.evaluation.step17_smoke import Guard, require, validate, STAGES
from . import digest, read

CURRENT = ContextVar("pilot_unit", default=None)


class Journal(httpx.AsyncBaseTransport):
    """Route concurrent native calls by occurrence, never by text-unit hash alone."""

    def __init__(self, folder: Path, inner, owners: dict):
        """Reject ambiguous or changed evidence before allowing any new request."""
        self.folder, self.inner, self.owners = folder, inner, owners
        self.stop = False
        self.summary = False
        self.guards = {}
        self.sequence = Counter()
        self.ids = set()
        self.request_ids = set()
        self.pending = set()
        self.active = set()
        self.replayed = 0
        for artifact in folder.glob("*/*"):
            stage = artifact.name.split(".")[0]
            require(
                stage in STAGES and (artifact.parent / f"{stage}.dispatch.json").is_file(),
                "incomplete_journal",
            )
        for path in folder.glob("*/*.dispatch.json"):
            stage = path.name.split(".")[0]
            prefix = path.parent / stage
            if stage == "summary":
                require(path.parent.name.startswith("summary-"), "invalid_summary")
            else:
                require(path.parent.name in owners, "unknown_occurrence")
                if stage == "gleaning":
                    require((path.parent / "initial.dispatch.json").exists(), "orphan_glean")
            receipt = prefix.with_suffix(".receipt.json")
            require(receipt.exists(), "ambiguous_dispatch")
            r = read(receipt)
            require(not r.get("failure") and r.get("status") == 200, "prior_failure")
            require(
                read(path)["client_request_id"] == r["client_request_id"]
                and digest(prefix.with_suffix(".request.json")) == r["request_sha256"]
                and digest(prefix.with_suffix(".response.bin")) == r["response_sha256"],
                "receipt_drift",
            )
            require(
                r["response_id"] not in self.ids and r["request_id"] not in self.request_ids,
                "duplicate_id",
            )
            self.ids.add(r["response_id"])
            self.request_ids.add(r["request_id"])
            raw = read(prefix.with_suffix(".response.bin"))
            checked = {}
            validate(raw, checked)
            require(all(r.get(k) == v for k, v in checked.items()), "receipt_drift")
            self.pending.add(prefix)

    def register(self, key, parser):
        """Bind a native parser and the shared duplicate-ID guard to one occurrence."""
        path = self.folder / key
        path.mkdir(exist_ok=True)
        guard = Guard(path, self.inner, summary_only=self.summary)
        guard.ids = self.ids
        guard.request_ids = self.request_ids
        guard.parser = parser
        self.guards[key] = guard
        return guard

    async def handle_async_request(self, request):
        """Replay verified identical payloads and block all further calls on failure."""
        require(not self.stop, "dispatch_stopped")
        task = asyncio.current_task()
        self.active.add(task)
        try:
            key = CURRENT.get()
            if self.summary:
                require(key is None, "summary_context")
                h = sha256(request.content).hexdigest()
                key = f"summary-{h}-{self.sequence[h]}"
                self.sequence[h] += 1
                guard = self.register(key, None)
                stage = "summary"
            else:
                guard = self.guards[key]
                require(len(guard.contents) < 2, "unexpected_retry")
                stage = STAGES[len(guard.contents)]
            prefix = guard.folder / stage
            if prefix in self.pending:
                require(
                    request.content == prefix.with_suffix(".request.json").read_bytes(), "replay_drift"
                )
                r = read(prefix.with_suffix(".receipt.json"))
                data = prefix.with_suffix(".response.bin").read_bytes()
                content = validate(json.loads(data), {})
                if not self.summary:
                    guard.check_extraction(content)
                    if stage == "initial":
                        guard.first = json.loads(request.content)["messages"][0]
                guard.contents.append(content)
                self.pending.remove(prefix)
                self.replayed += 1
                return httpx.Response(
                    200,
                    content=data,
                    headers={"x-request-id": r["request_id"], "content-type": "application/json"},
                )
            return await guard.handle_async_request(request)
        except BaseException:
            self.stop = True
            raise
        finally:
            self.active.discard(task)

    async def aclose(self):
        """Close the one underlying provider transport."""
        await self.inner.aclose()

    def accounting(self):
        """Sum authentic receipts only, keeping absent detail fields distinct from zero."""
        groups = defaultdict(Counter)
        for path in self.folder.glob("*/*.dispatch.json"):
            receipt = path.with_name(path.name.replace("dispatch", "receipt"))
            r = read(receipt) if receipt.exists() else {}
            usage = r.get("usage") or {}
            details = usage.get("prompt_tokens_details") or {}
            for label in ("overall", self.owners.get(path.parent.name, "pooled_summary")):
                c = groups[label]
                c["dispatched"] += 1
                c[path.name.split(".")[0] + "_requests"] += 1
                c["failed"] += int(bool(r.get("failure")))
                c["ambiguous"] += int(not r or not r.get("status"))
                c["elapsed_ms"] += r.get("elapsed_ms", 0)
                for field, source in [
                    ("prompt_tokens", usage),
                    ("completion_tokens", usage),
                    ("cached_tokens", details),
                    ("cache_write_tokens", details),
                    ("reasoning_tokens", r),
                ]:
                    if isinstance(source, dict) and type(source.get(field)) is int:
                        c[field] += source[field]
                    else:
                        c[field + "_missing"] += 1
        return dict(groups)
