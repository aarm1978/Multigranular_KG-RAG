"""Production HTTP boundary. One logical key per occurrence/stage or summary row/step."""
import asyncio
from collections import Counter, defaultdict
from contextvars import ContextVar
from hashlib import sha256
import json
from pathlib import Path
import time

import httpx

from src.evaluation.step17_smoke import Guard, require, validate, STAGES, ENDPOINT, PARAMETERS
from src.evaluation.step17_pilot.hybrid import Hybrid, encoded
from src.evaluation.step17_pilot.capacity import REASON, capacity
from src.evaluation.step17_pilot.journal import CURRENT
from .compatibility import check_binding
from .store import pack

SUMMARY = ContextVar("production_summary", default=None)


def digest(data):
    """Hash exact bytes."""
    return sha256(data).hexdigest()


def native(payload, tier):
    """Reverse only the authorized top-level tier substitution for comparison."""
    body = json.loads(payload)
    require(body["service_tier"] == tier, "tier_drift")
    body["service_tier"] = "flex"
    original = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    require(encoded(original, tier) == payload, "physical_drift")
    return original


class DurableGuard(Guard):
    """Keep the pilot's request checks and validation, replacing only file persistence."""

    def record(self, path, value):
        """Commit before dispatch, then commit the raw response and receipt atomically."""
        if path.name.endswith(".request.json"):
            self.payload = value
            self.raw = b""
        elif path.name.endswith(".dispatch.json"):
            self.sent = value["client_request_id"]
            self.owner.add("dispatch", self.key, value, self.payload)
        elif path.name.endswith(".response.bin"):
            self.raw = value
        else:
            if (
                getattr(self, "sent", None) == value["client_request_id"]
                and self.key in self.owner.inflight
            ):
                self.owner.add("outcome", self.key, value, self.raw)


class Production(httpx.AsyncBaseTransport):
    """Reconcile all prior work before opening any new physical exchange."""

    def __init__(self, store, inner, owners, binding, imports, retry=False):
        """Index only references to stored completions, preserving all physical history."""
        self.store, self.inner, self.owners = store, inner, owners
        self.halt = asyncio.Event()
        self.hybrid = Hybrid()
        self.active = set()
        self.guards = {}
        self.ids = set()
        self.request_ids = set()
        self.clients = set()
        self.accepted_ids = set()
        self.accepted_requests = set()
        self.previous = {}
        self.session = defaultdict(Counter)
        self.restoring = True
        self.inflight = {}
        self.state = {}
        self.payloads = {}
        self.success = {}
        self.pending = set()
        self.units = {}
        self.usage = defaultdict(Counter)
        self.replayed = self.reused = self.completed = self.summaries = 0
        self.phase = "recovery"
        self.started = time.monotonic()
        self.summary = False
        self.finished = None
        self.routes = []
        self.imports = imports
        for seq, event, body in store.verify():
            if seq % 5000 == 0:
                print(
                    f"Verifying durable event {seq} · {time.monotonic()-self.started:.0f}s", flush=True
                )
            kind, key, data = event["kind"], event["key"], event["data"]
            if seq == 1:
                require(kind == "binding", "restart_drift")
                check_binding(body, binding)
            else:
                require(not self.finished, "after_completion")
                self.index(seq, kind, key, data, body)
        self.restoring = False
        if not store.n:
            store.append("binding", "", {}, pack(binding))
        if self.finished:
            return
        self.hybrid.restore(self.routes)
        for key, (data, request, response) in imports.items():
            if key not in self.state:
                self.add("pilot", key, dict(data, size=len(request)), request + response)
            require(self.state[key] == "pilot", "pilot_conflict")
        uncertain = set(self.inflight) | {k for k, v in self.state.items() if v == "ambiguous"}
        require(not uncertain or retry, f"ambiguous_dispatches={len(uncertain)}")
        if uncertain:
            print(
                f"Explicit ambiguous recovery · {len(uncertain)} unresolved · possible duplicate billing",
                flush=True,
            )
        self.retry = uncertain
        self.pending = set(self.state)
        self.pending.update(self.inflight)

    def add(self, kind, key, data, body=b""):
        """Publish a durable record to the in-process index."""
        if kind == "dispatch":
            data = dict(
                data, prior_client_id=self.previous.get(key), prior_state=self.state.get(key, "new")
            )
        seq = self.store.append(kind, key, data, body)
        self.index(seq, kind, key, data, body)

    def index(self, seq, kind, key, data, body):
        """Apply one immutable event, both during live execution and reconstruction."""
        if kind == "final":
            self.finished = data
            return
        if kind == "unit":
            require(
                key in self.owners
                and key not in self.units
                and all(key + "/" + s in self.success for s in STAGES[:2]),
                "unit_conflict",
            )
            self.units[key] = seq
            return
        require(key not in self.success, "duplicate_completion")
        if kind == "pilot":
            origin, request, response = self.imports[key]
            require(
                data == dict(origin, size=len(request)) and body == request + response, "pilot_drift"
            )
            r = origin["receipt"]
            self.payloads[key] = digest(native(request, r.get("requested_tier", "flex")))
            self.accept(seq, key, r, response, "pilot")
            return
        if kind == "dispatch":
            tier = data["requested_tier"]
            logical = digest(native(body, tier))
            require(
                data["request_sha256"] == digest(body)
                and self.payloads.setdefault(key, logical) == logical
                and data["client_request_id"] not in self.clients
                and key.endswith("/" + data["stage"]),
                "dispatch_drift",
            )
            require(
                data["prior_client_id"] == self.previous.get(key)
                and data["prior_state"] == self.state.get(key, "new"),
                "attempt_lineage",
            )
            self.previous[key] = data["client_request_id"]
            self.clients.add(data["client_request_id"])
            if key in self.inflight:
                self.count(key, dict(self.inflight[key], elapsed_ms=0), "ambiguous")
            self.inflight[key] = data
            self.state[key] = "ambiguous"
            self.count(key, data, "dispatched")
            return
        require(kind == "outcome" and key in self.inflight, "orphan_outcome")
        d = self.inflight.pop(key)
        require(
            all(
                data.get(k) == v
                for k, v in d.items()
                if k not in ("started_ns", "prior_client_id", "prior_state")
            ),
            "receipt_drift",
        )
        if "response_sha256" not in data:
            self.count(key, data, "ambiguous")
            return
        require(digest(body) == data["response_sha256"], "body_drift")
        if data.get("failure"):
            # A malformed success, gateway timeout or unidentified reply may be billable.
            confirmed = (
                400 <= data["status"] < 600
                and data["status"] not in (408, 504)
                and data.get("request_id")
                and data["failure"] == "http_error"
            )
            self.state[key] = "failure" if confirmed else "ambiguous"
            self.count(key, data, "failed" if confirmed else "ambiguous")
        elif data["status"] == 429:
            require(
                data["retry_reason"] == REASON and capacity(429, data["request_id"], body),
                "capacity_drift",
            )
            self.state[key] = "fallback"
            self.count(key, data, "capacity_rejections")
            self.routes.append(data)
        else:
            require(data["status"] == 200, "invalid_status")
            self.accept(seq, key, data, body, "production")
            self.count(key, data, "successful")
            if data["route"] == "probe":
                self.routes.append(data)
        if data.get("request_id"):
            # Guard has already checked uniqueness in the live path.
            self.request_ids.add(data["request_id"])

    def accept(self, seq, key, r, body, source):
        """Validate returned tier and authentic usage before making a response replayable."""
        checked = {}
        validate(json.loads(body), checked, tier=r.get("requested_tier", "flex"))
        require(
            digest(body) == r["response_sha256"] and all(r[k] == v for k, v in checked.items()),
            "completion_drift",
        )
        require(
            r["response_id"] not in self.accepted_ids and r["request_id"] not in self.accepted_requests,
            "duplicate_id",
        )
        self.accepted_ids.add(r["response_id"])
        self.accepted_requests.add(r["request_id"])
        self.success[key] = seq
        self.state[key] = source
        self.ids.add(r["response_id"])
        self.request_ids.add(r["request_id"])

    def count(self, key, r, outcome):
        """Group physical attempts once per view, including usage on failed responses."""
        tier, stage = r["requested_tier"], r["stage"]
        family = self.owners.get(key.split("/")[0], "pooled_summary")
        views = [self.usage]
        if not self.restoring and not (outcome == "ambiguous" and "started_ns" in r):
            views.append(self.session)
        labels = ("overall", family, tier, tier + "/" + stage, stage)
        for c in (view[label] for view in views for label in labels):
            c[outcome] += 1
            if outcome == "dispatched":
                continue
            c["elapsed_ms"] += r["elapsed_ms"]
            if outcome == "capacity_rejections":
                continue
            usage = r.get("usage") or {}
            if not isinstance(usage, dict):
                continue
            details = usage.get("prompt_tokens_details") or {}
            for field, src in (
                ("prompt_tokens", usage),
                ("completion_tokens", usage),
                ("cached_tokens", details),
                ("cache_write_tokens", details),
                ("reasoning_tokens", r),
            ):
                if isinstance(src, dict) and type(src.get(field)) is int:
                    c[field] += src[field]
                else:
                    c[field + "_missing"] += 1

    @property
    def stop(self):
        """Expose the pilot's fatal-stop interface."""
        return self.halt.is_set()

    @stop.setter
    def stop(self, value):
        """Stop all future requests after any worker failure."""
        if value:
            self.halt.set()

    def register(self, key, parser):
        """Bind the parser and duplicate-ID guards to one occurrence."""
        guard = DurableGuard(Path("."), self.inner, summary_only=self.summary)
        guard.owner = self
        guard.parser = parser
        guard.ids = self.ids
        guard.request_ids = self.request_ids
        if not self.summary:
            self.guards[key] = guard
        return guard

    def progress(self, phase=None):
        """Report progress without printing source material or provider errors."""
        if phase:
            self.phase = phase
        print(
            f"{self.phase} · units {self.completed}/{len(self.owners)} · recovered {self.reused} units · "
            f"replayed {self.replayed} requests · summaries {self.summaries} · {time.monotonic()-self.started:.0f}s",
            flush=True,
        )

    async def handle_async_request(self, request):
        """Replay matching requests or execute the reviewed hybrid policy."""
        require(not self.stop, "dispatch_stopped")
        task = asyncio.current_task()
        self.active.add(task)
        try:
            if self.summary:
                row = SUMMARY.get()
                require(row is not None, "unbound_summary")
                key = f"{row[0]}/{row[1]}/summary"
                row[1] += 1
                guard = self.register(key, None)
            else:
                position = CURRENT.get()
                guard = self.guards[position]
                require(len(guard.contents) < 2, "unexpected_retry")
                key = position + "/" + STAGES[len(guard.contents)]
            guard.key = key
            payload = request.content
            body = json.loads(payload)
            messages = body.pop("messages")
            require(
                request.method == "POST"
                and str(request.url) == ENDPOINT
                and body == PARAMETERS
                and self.payloads.get(key, digest(payload)) == digest(payload),
                "payload_drift",
            )
            self.pending.discard(key)
            if key in self.success:
                data, raw = self.store.get(self.success[key])
                if self.state[key] == "pilot":
                    raw = raw[data["size"] :]
                    data = data["receipt"]
                require(digest(raw) == data["response_sha256"], "response_drift")
                content = validate(json.loads(raw), {}, tier=data.get("requested_tier", "flex"))
                if not self.summary:
                    guard.check_extraction(content)
                    if not guard.contents:
                        guard.first = messages[0]
                    else:
                        require(
                            messages[0] == guard.first and messages[1]["content"] == guard.contents[0],
                            "history",
                        )
                    guard.contents.append(content)
                self.replayed += 1
                response = httpx.Response(
                    200,
                    content=raw,
                    headers={"x-request-id": data["request_id"], "content-type": "application/json"},
                )
            else:
                require(
                    request.headers.get("authorization", "").strip().startswith("Bearer "),
                    "unauthenticated",
                )
                if self.state.get(key) == "ambiguous":
                    require(key in self.retry, "ambiguous_dispatch")
                    self.retry.remove(key)
                response = await self.hybrid.send(
                    guard, request, int(self.state.get(key) == "fallback"), self.halt
                )
            if self.summary:
                self.summaries += 1
                if self.summaries % 50 == 0:
                    self.progress()
            return response
        except BaseException:
            self.stop = True
            raise
        finally:
            self.active.discard(task)

    async def aclose(self):
        """Close the provider transport."""
        await self.inner.aclose()
