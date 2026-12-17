"""Bounded recovery only for confirmed OpenAI Flex capacity rejections."""
import asyncio
from email.utils import parsedate_to_datetime
import json
import math
from pathlib import Path
import random
import time

from src.evaluation.step17_smoke import PARAMETERS, require
from . import digest, read

DELAYS = (15, 30, 60, 120, 240, 300)
REASON = "flex_unavailable"


def capacity(status, request_id, raw: bytes) -> bool:
    """Require an identifiable HTTP rejection, never an exception string or partial completion."""
    if status != 429 or not isinstance(request_id, str) or not request_id.strip() or "," in request_id:
        return False
    try:
        data = json.loads(raw)
    except (UnicodeError, ValueError):
        return False
    if not isinstance(data, dict) or any(k in data for k in ("usage", "choices", "id")):
        return False
    error = data.get("error")
    return (
        data.get("service_tier", "flex") == "flex"
        and isinstance(error, dict)
        and error.get("type") == "resource_unavailable"
        and error.get("code") == REASON
    )


def verify_v1(root: Path) -> dict:
    """Require exactly the four failed initial attempts bound to the sealed v1 population."""
    ledger = root / "ledger"
    population = root / "population"
    binding = read(ledger / "binding.json")
    require(binding["population"] == digest(population / "population.json"), "v1_population")
    require(
        read(population / "population.json")["hashes"]["selection.json"]
        == digest(population / "selection.json"),
        "v1_selection",
    )
    first = {str(row["position"]) for row in read(population / "selection.json")[:4]}
    attempts = list((root / "attempts").iterdir())
    require(len(attempts) == 1 and not (root / "completed.json").exists(), "v1_attempts")
    result_path = attempts[0] / "result.json"
    result = read(result_path)
    counts = result["usage"]["overall"]
    require(
        result["status"] == "failed"
        and result["completed_units"] == 0
        and result["replayed"] == 0
        and counts["ambiguous"] == 0
        and all(counts[k] == 4 for k in ("dispatched", "initial_requests", "failed")),
        "v1_outcome",
    )
    expected = {
        ledger / key / ("initial." + suffix)
        for key in first
        for suffix in ("request.json", "response.bin", "dispatch.json", "receipt.json")
    }
    actual = {p for p in ledger.rglob("*") if p.is_file() and p.name != ".DS_Store"}
    require(len(first) == 4 and actual == expected | {ledger / "binding.json"}, "v1_ledger")
    ids, clients = set(), set()
    for key in first:
        folder = ledger / key
        dispatch = read(folder / "initial.dispatch.json")
        r = read(folder / "initial.receipt.json")
        request = read(folder / "initial.request.json")
        messages = request.pop("messages")
        require(
            request == PARAMETERS and len(messages) == 1 and messages[0]["role"] == "user", "v1_request"
        )
        require(
            dispatch["stage"] == r["stage"] == "initial"
            and r["failure"] == "http_error"
            and dispatch["client_request_id"] == r["client_request_id"]
            and r["client_request_id"]
            and dispatch["request_sha256"]
            == r["request_sha256"]
            == digest(folder / "initial.request.json")
            and r["response_sha256"] == digest(folder / "initial.response.bin")
            and capacity(r["status"], r["request_id"], (folder / "initial.response.bin").read_bytes()),
            "v1_rejection",
        )
        ids.add(r["request_id"])
        clients.add(r["client_request_id"])
    require(len(ids) == len(clients) == 4, "v1_duplicate_ids")
    return {str(p.relative_to(root)): digest(p) for p in sorted(actual | {result_path})}


def retry_after(headers, now: float) -> float:
    """Honor HTTP-date, seconds and millisecond hints using the longest valid delay."""
    delays = [0.0]
    for name, scale in (("retry-after", 1), ("retry-after-ms", 0.001)):
        for value in headers.get_list(name):
            try:
                delay = float(value) * scale
            except ValueError:
                if name != "retry-after":
                    continue
                try:
                    delay = parsedate_to_datetime(value).timestamp() - now
                except (ValueError, TypeError, OverflowError):
                    continue
            if math.isfinite(delay):
                delays.append(delay)
    return max(delays)


async def pause(halt, seconds):
    """Sleep until the deadline or a fatal peer signal."""
    try:
        await asyncio.wait_for(halt.wait(), seconds)
    except TimeoutError:
        pass


class Cooldown:
    """One event-loop-wide deadline. Persist wall time and wait on monotonic time."""

    def __init__(self):
        """Initialize an interruptible gate shared by all workers."""
        self.deadline = 0.0
        self.halt = asyncio.Event()
        self.count = 0

    def restore(self, receipt):
        """Carry remaining cooldown across explicit restarts."""
        self.count += 1
        self.deadline = max(self.deadline, time.monotonic() + receipt["retry_at"] - time.time())

    def rejected(self, response, raw, receipt):
        """Classify only the actual response supplied by the guarded transport."""
        if not capacity(response.status_code, receipt["request_id"], raw):
            return False
        n = receipt["attempt"]
        now = time.time()
        hint = retry_after(response.headers, now)
        receipt.update(retry_reason=REASON, retry_after_seconds=hint, rejected_at=now)
        if n > len(DELAYS):
            self.halt.set()
            print("Flex rejection: retry budget exhausted.", flush=True)
            return True
        delay = max(DELAYS[n - 1], hint) + random.uniform(0.1, 1.0)
        receipt.update(retry_at=now + delay, delay_seconds=delay)
        self.restore(receipt)
        print(
            f"Flex rejection {self.count} · retry {n}/{len(DELAYS)} · shared cooldown "
            f"{self.deadline-time.monotonic():.1f}s",
            flush=True,
        )
        return True

    async def wait(self):
        """Recheck extensions before dispatch. A fatal peer wakes all sleepers."""
        while not self.halt.is_set():
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                return
            await pause(self.halt, remaining)
        require(False, "dispatch_stopped")
