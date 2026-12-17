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
from .hybrid import Hybrid, encoded
from .capacity import Cooldown, DELAYS, REASON, capacity

CURRENT = ContextVar("pilot_unit", default=None)


class Journal(httpx.AsyncBaseTransport):
    """Route concurrent native calls by occurrence, never by text-unit hash alone."""

    def __init__(self, folder: Path, inner, owners: dict, *, archive=False, hybrid=False, source=None):
        """Reject ambiguous or changed evidence before allowing any new request."""
        self.folder, self.inner, self.owners = folder, inner, owners
        self.cooldown = Cooldown()
        self.hybrid = Hybrid() if hybrid else None
        self.archive = archive
        self.recovered = {}
        events = []
        self.summary = False
        self.guards = {}
        self.sequence = Counter()
        self.ids = set()
        self.request_ids = set()
        self.pending = {}
        self.attempts = Counter()
        self.payloads = {}
        clients = set()
        self.active = set()
        self.replayed = 0
        if source is not None:
            self.ids.update(source.ids)
            self.request_ids.update(source.request_ids)
            for old, physical in source.pending.items():
                logical = folder / old.parent.name / old.name
                self.payloads[logical] = source.payloads[old]
                if physical:
                    self.pending[logical] = physical
        for artifact in folder.glob("*/*"):
            stem = artifact.name.split(".")[0]
            require((artifact.parent / f"{stem}.dispatch.json").is_file(), "incomplete_journal")
        for path in sorted(folder.glob("*/*.dispatch.json")):
            stem = path.name.split(".")[0]
            stage, suffix = stem.split("-")
            prefix = path.parent / stem
            logical = path.parent / stage
            n = self.attempts[logical] + 1
            require(
                stage in STAGES
                and suffix == f"{n:02d}"
                and n <= len(DELAYS) + 1
                and self.pending.get(logical) is None,
                "attempt_sequence",
            )
            if stage == "summary":
                require(path.parent.name.startswith("summary-"), "invalid_summary")
            else:
                require(path.parent.name in owners, "unknown_occurrence")
            receipt = prefix.with_suffix(".receipt.json")
            require(receipt.exists(), "ambiguous_dispatch")
            r = read(receipt)
            d = read(path)
            require(not r.get("failure") and r.get("status"), "prior_failure")
            payload = digest(prefix.with_suffix(".request.json"))
            logical_sha = payload
            tier = "flex"
            if self.hybrid:
                tier = d["requested_tier"]
                route = d["route"]
                require(
                    (n, tier, route)
                    in {
                        (1, "flex", "preferred"),
                        (1, "flex", "probe"),
                        (1, "default", "cooldown"),
                        (2, "default", "fallback"),
                    }
                    and all(d[k] == r[k] for k in ("requested_tier", "route", "probe_cutoff")),
                    "route_drift",
                )
                body = read(prefix.with_suffix(".request.json"))
                require(body["service_tier"] == tier, "tier_drift")
                body["service_tier"] = "flex"
                native = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
                require(
                    encoded(native, tier) == prefix.with_suffix(".request.json").read_bytes(),
                    "payload_drift",
                )
                logical_sha = sha256(native).hexdigest()
                events.append(r)
            require(
                d["stage"] == r["stage"] == stage
                and d["attempt"] == r["attempt"] == n
                and d["client_request_id"] == r["client_request_id"]
                and r["client_request_id"]
                and logical_sha == self.payloads.setdefault(logical, logical_sha)
                and payload == d["request_sha256"] == r["request_sha256"]
                and digest(prefix.with_suffix(".response.bin")) == r["response_sha256"],
                "receipt_drift",
            )
            require(
                r["request_id"]
                and r["request_id"] not in self.request_ids
                and r["client_request_id"] not in clients,
                "duplicate_id",
            )
            self.request_ids.add(r["request_id"])
            clients.add(r["client_request_id"])
            self.attempts[logical] = n
            if r["status"] != 200:
                require(
                    r.get("retry_reason") == REASON
                    and capacity(
                        r["status"], r["request_id"], prefix.with_suffix(".response.bin").read_bytes()
                    ),
                    "prior_failure",
                )
                if self.hybrid or (archive and n > len(DELAYS)):
                    self.pending[logical] = None
                    continue
                require(n <= len(DELAYS), "flex_exhausted")
                require(
                    r["delay_seconds"] > max(DELAYS[n - 1], r["retry_after_seconds"])
                    and r["retry_at"] == r["rejected_at"] + r["delay_seconds"],
                    "cooldown_drift",
                )
                self.cooldown.restore(r)
                self.pending[logical] = None
                continue
            require("retry_reason" not in r, "receipt_drift")
            require(r["response_id"] not in self.ids, "duplicate_id")
            self.ids.add(r["response_id"])
            checked = {}
            validate(read(prefix.with_suffix(".response.bin")), checked, tier=tier)
            require(all(r.get(k) == v for k, v in checked.items()), "receipt_drift")
            self.pending[logical] = prefix
        if self.hybrid:
            self.hybrid.restore(events)
        for logical in self.pending:
            if logical.name == "gleaning":
                require(self.pending.get(logical.with_name("initial")), "orphan_glean")

    @property
    def stop(self):
        """Share fatal stops with waiting workers."""
        return self.cooldown.halt.is_set()

    @stop.setter
    def stop(self, value):
        """Never clear a fatal stop."""
        if value:
            self.cooldown.halt.set()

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
        require(not self.stop and not self.archive, "dispatch_stopped")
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
            logical = guard.folder / stage
            payload = sha256(request.content).hexdigest()
            require(self.payloads.get(logical, payload) == payload, "replay_drift")
            prefix = self.pending.pop(logical, None)
            if prefix is not None:
                r = read(prefix.with_suffix(".receipt.json"))
                tier = r.get("requested_tier", "flex")
                expected = encoded(request.content, tier) if self.hybrid else request.content
                require(expected == prefix.with_suffix(".request.json").read_bytes(), "replay_drift")
                if prefix.parent.parent != self.folder:
                    self.recovered[str(logical.relative_to(self.folder))] = dict(
                        source="v2",
                        receipt=str(
                            prefix.with_suffix(".receipt.json").relative_to(prefix.parent.parent)
                        ),
                        request_id=r["request_id"],
                        response_id=r["response_id"],
                        request_sha256=r["request_sha256"],
                        response_sha256=r["response_sha256"],
                    )
                data = prefix.with_suffix(".response.bin").read_bytes()
                require(sha256(data).hexdigest() == r["response_sha256"], "replay_drift")
                content = validate(json.loads(data), {}, tier=tier)
                if not self.summary:
                    guard.check_extraction(content)
                    if stage == "initial":
                        guard.first = json.loads(request.content)["messages"][0]
                guard.contents.append(content)
                self.replayed += 1
                return httpx.Response(
                    200,
                    content=data,
                    headers={"x-request-id": r["request_id"], "content-type": "application/json"},
                )
            auth = request.headers.get("Authorization", "")
            require(auth.startswith("Bearer ") and auth[7:].strip(), "unauthenticated")
            if self.hybrid:
                return await self.hybrid.send(guard, request, self.attempts[logical], self.cooldown.halt)
            for n in range(self.attempts[logical] + 1, len(DELAYS) + 2):
                await self.cooldown.wait()
                physical = httpx.Request(
                    request.method,
                    request.url,
                    headers=request.headers,
                    content=request.content,
                    extensions=request.extensions,
                )
                response = await guard.send_attempt(
                    physical, attempt=n, on_rejection=self.cooldown.rejected
                )
                if response.status_code == 200:
                    return response
                await response.aclose()
            require(False, "flex_exhausted")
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
            labels = ["overall", self.owners.get(path.parent.name, "pooled_summary")]
            if self.hybrid or self.archive:
                d = read(path)
                tier = d.get("requested_tier", "flex")
                labels.extend([tier, tier + "/" + d["stage"]])
            for label in labels:
                c = groups[label]
                c["dispatched"] += 1
                c[path.name.split("-")[0] + "_requests"] += 1
                if r.get("retry_reason") == REASON:
                    c["capacity_rejections"] += 1
                    c["capacity_elapsed_ms"] += r["elapsed_ms"]
                    c["exhausted"] += int(r["attempt"] > len(DELAYS))
                    continue
                c["successful"] += int(r.get("status") == 200 and not r.get("failure"))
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
