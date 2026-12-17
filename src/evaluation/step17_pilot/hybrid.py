"""Explicit pilot v3 routing and read-only v2 recovery."""
import json
import time
from pathlib import Path

import httpx

from src.evaluation.step17_smoke import PARAMETERS, require
from . import digest, read
from .capacity import REASON, capacity, retry_after


def encoded(content: bytes, tier: str) -> bytes:
    """Require the native compact payload. Change only its top-level service tier."""
    body = json.loads(content)
    require(body.get("service_tier") == "flex" and tier in ("flex", "default"), "logical_tier")
    require(
        json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode() == content,
        "payload_encoding",
    )
    body["service_tier"] = tier
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()


class Hybrid:
    """Single-event-loop shared Flex circuit. Route changes never await between check and dispatch."""

    def __init__(self):
        """Start with Flex preferred."""
        self.until = 0.0
        self.deadline = 0.0
        self.probing = False

    def extend(self, until):
        """Preserve the longest active Retry-After across concurrent rejections."""
        self.until = max(self.until, until)
        self.deadline = max(self.deadline, time.monotonic() + until - time.time())

    def route(self, fallback):
        """Reserve at most one probe after expiry, without delaying other requests."""
        if fallback:
            return "default", "fallback"
        if not self.until:
            return "flex", "preferred"
        if self.probing or time.monotonic() < self.deadline:
            return "default", "cooldown"
        self.probing = True
        return "flex", "probe"

    def rejected(self, response, raw, receipt):
        """Authorize just one default attempt after a confirmed Flex rejection."""
        if receipt["requested_tier"] != "flex" or not capacity(
            response.status_code, receipt["request_id"], raw
        ):
            return False
        now = time.time()
        hint = retry_after(response.headers, now)
        delay = hint
        receipt.update(
            retry_reason=REASON, rejected_at=now, retry_after_seconds=hint, retry_at=now + delay
        )
        self.extend(now + delay)
        if receipt["route"] == "probe":
            self.probing = False
        print(
            f"Flex capacity rejection · Standard fallback · Flex cooldown {self.until-now:.1f}s",
            flush=True,
        )
        return True

    async def send(self, guard, request, prior, halt):
        """Make one physical attempt, plus at most one immediate fallback."""
        for n in range(prior + 1, 3):
            require(not halt.is_set(), "dispatch_stopped")
            tier, route = self.route(n == 2)
            cutoff = self.until
            body = encoded(request.content, tier)
            headers = httpx.Headers(request.headers)
            headers["content-length"] = str(len(body))
            physical = httpx.Request(
                request.method, request.url, headers=headers, content=body, extensions=request.extensions
            )
            response = await guard.send_attempt(
                physical,
                attempt=n,
                on_rejection=self.rejected,
                routing=dict(
                    requested_tier=tier, route=route, probe_cutoff=cutoff if route == "probe" else 0
                ),
            )
            if response.status_code == 200:
                if route == "probe":
                    self.probing = False
                    if self.until == cutoff:
                        self.until = self.deadline = 0.0
                return response
            await response.aclose()
        require(False, "fallback_exhausted")

    def restore(self, receipts):
        """Reconstruct cooldown from confirmed rejections and successful probes only."""
        latest = cleared = 0
        for r in receipts:
            if r["status"] == 429:
                require(
                    r["requested_tier"] == "flex"
                    and r["retry_at"] == r["rejected_at"] + r["retry_after_seconds"],
                    "cooldown_drift",
                )
                latest = max(latest, r["retry_at"])
            elif r["route"] == "probe":
                cleared = max(cleared, r["probe_cutoff"])
        if latest > cleared:
            self.extend(latest)


# The failed v2 ledger is a specific historical run, not a general import mechanism.
SUCCESSES = {("7", "initial"), ("7", "gleaning"), ("190", "initial")}
REJECTIONS = {("190", "gleaning"): 6, ("375", "initial"): 7, ("401", "initial"): 7, ("73", "initial"): 5}


def verify_v2(root: Path, v1: dict, population: str, owners: dict):
    """Validate the complete predecessor before admitting any v3 dispatch."""
    from .journal import Journal

    ledger = root / "ledger"
    binding = read(ledger / "binding.json")
    require(
        binding["predecessor"] == v1
        and binding["population"] == population
        and binding["versions"]["graphrag"] == "3.3.0",
        "v2_binding",
    )
    attempts = list((root / "attempts").iterdir())
    require(len(attempts) == 1 and not (root / "completed.json").exists(), "v2_attempts")
    result_path = attempts[0] / "result.json"
    result = read(result_path)
    require(
        result["status"] == "failed" and result["completed_units"] == 1 and result["replayed"] == 0,
        "v2_result",
    )
    archive = Journal(ledger, None, owners, archive=True)
    expected = {ledger / "binding.json"}
    for (key, stage), count in {**REJECTIONS, **dict.fromkeys(SUCCESSES, 1)}.items():
        logical = ledger / key / stage
        require(
            archive.attempts[logical] == count
            and (archive.pending[logical] is not None) == ((key, stage) in SUCCESSES),
            "v2_inventory",
        )
        for i in range(1, count + 1):
            prefix = ledger / key / f"{stage}-{i:02d}"
            expected.update(
                prefix.with_suffix(s)
                for s in (".dispatch.json", ".request.json", ".receipt.json", ".response.bin")
            )
            r = read(prefix.with_suffix(".receipt.json"))
            body = read(prefix.with_suffix(".request.json"))
            messages = body.pop("messages")
            require(
                body == PARAMETERS
                and [m["role"] for m in messages]
                == (["user"] if stage == "initial" else ["user", "assistant", "user"]),
                "v2_payload",
            )
            if stage == "gleaning":
                first = ledger / key / "initial-01"
                require(
                    messages[0] == read(first.with_suffix(".request.json"))["messages"][0]
                    and messages[1]["content"]
                    == read(first.with_suffix(".response.bin"))["choices"][0]["message"]["content"],
                    "v2_history",
                )
            if (key, stage) in REJECTIONS:
                require(r["status"] == 429 and r["retry_after_seconds"] == 300, "v2_capacity")
    require(
        expected == {p for p in ledger.rglob("*") if p.is_file() and p.name != ".DS_Store"}, "v2_files"
    )
    counts = archive.accounting()["overall"]
    recorded = result["usage"]["overall"]
    # The file enumeration order can change the last bits of summed milliseconds.
    for key in ("elapsed_ms", "capacity_elapsed_ms"):
        counts[key] = round(counts[key], 3)
        recorded[key] = round(recorded[key], 3)
    require(
        all(
            counts[k] == v
            for k, v in dict(
                dispatched=28, successful=3, capacity_rejections=25, exhausted=2, failed=0, ambiguous=0
            ).items()
        )
        and counts == recorded,
        "v2_totals",
    )
    pins = {str(p.relative_to(root)): digest(p) for p in sorted(expected | {result_path})}
    return archive, pins
