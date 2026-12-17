"""Synthetic offline Step 17 population, HTTP, restart and native graph checks."""
import asyncio
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


def rejection(i, status=429, kind="resource_unavailable", code="flex_unavailable", after="0"):
    """Construct a synthetic HTTP error with an optional provider request ID."""
    import httpx

    headers = {"retry-after": after}
    if i is not None:
        headers["x-request-id"] = f"reject-{i}"
    return httpx.Response(status, headers=headers, json={"error": {"type": kind, "code": code}})


def request():
    """Build a synthetic authenticated extraction payload."""
    import httpx
    from src.evaluation.step17_smoke import ENDPOINT, PARAMETERS

    return httpx.Request(
        "POST",
        ENDPOINT,
        headers={"Authorization": "Bearer synthetic"},
        json=dict(PARAMETERS, messages=[dict(role="user", content="Same text")]),
    )


class Clock:
    """Simulate both clocks without altering asyncio's event loop."""

    now = 1000.0

    def time(self):
        """Return simulated seconds."""
        return self.now

    monotonic = time

    async def pause(self, halt, seconds):
        """Advance deterministically, then yield to other workers."""
        self.now += seconds
        await asyncio.sleep(0)


@unittest.skipUnless(importlib.util.find_spec("graphrag"), "requires graphrag-baseline")
class Pilot(unittest.TestCase):
    """Run the installed native implementation only on invented fixtures."""

    def setUp(self):
        """Block every external connection before importing native modules."""
        self.enterContext(
            patch.dict(
                os.environ,
                dict(
                    LITELLM_LOCAL_MODEL_COST_MAP="True",
                    HF_HUB_OFFLINE="1",
                    TRANSFORMERS_OFFLINE="1",
                    GRAPHRAG_API_KEY="synthetic",
                    GRAPHRAG_RUN_ID="test",
                ),
            )
        )
        for name in ["socket.socket.connect", "socket.getaddrinfo", "tiktoken.load.read_file"]:
            self.enterContext(patch(name, side_effect=AssertionError("offline")))
        from src.evaluation.step17_smoke.__main__ import config
        from src.evaluation.step17_pilot import FAMILIES, prepare

        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cfg = config()
        self.calls = []
        self.active = self.peak = 0
        self.fail = False
        docs = []
        refs = []
        for f in FAMILIES:
            for i in range(11):
                uid = f + "-" + str(i)
                docs.append(dict(id=uid, title="Title", text="Same text"))
                refs.append(dict(id=uid, family=f, kind="primary", parent_id=None))
        pins = {}
        for name, rows in [("documents.jsonl", docs), ("manifest.jsonl", refs)]:
            data = b"".join(json.dumps(x).encode() + b"\n" for x in rows)
            (self.root / name).write_bytes(data)
            pins[name] = hashlib.sha256(data).hexdigest()
        (self.root / "summary.json").write_text(
            json.dumps(
                dict(status="ready", artifacts=len(docs), documents=len(docs), output_sha256=pins)
            )
        )
        self.report = asyncio.run(
            prepare(self.cfg, self.root, self.root / "population", expected=len(docs))
        )

        self.v2 = self.root / "v2"
        self.clock = Clock()
        self.enterContext(patch("src.evaluation.step17_pilot.capacity.time", self.clock))
        self.enterContext(patch("src.evaluation.step17_pilot.capacity.pause", self.clock.pause))
        self.enterContext(patch("src.evaluation.step17_pilot.hybrid.time", self.clock))
        asyncio.run(self.predecessor())

    async def predecessor(self):
        """Generate the four earlier failures using the original single-shot guard."""
        import httpx
        from src.evaluation.step17_pilot import digest, read
        from src.evaluation.step17_smoke import Guard, Stop, save

        ledger = self.root / "ledger"
        ledger.mkdir()
        save(ledger / "binding.json", dict(population=digest(self.root / "population/population.json")))
        for row in read(self.root / "population/selection.json")[:4]:
            folder = ledger / str(row["position"])
            folder.mkdir()
            guard = Guard(folder, httpx.MockTransport(lambda req: rejection(folder.name)))
            with self.assertRaisesRegex(Stop, "http_error"):
                await guard.handle_async_request(request())
        attempt = self.root / "attempts" / "original"
        attempt.mkdir(parents=True)
        save(
            attempt / "result.json",
            dict(
                status="failed",
                completed_units=0,
                replayed=0,
                usage=dict(overall=dict(ambiguous=0, dispatched=4, initial_requests=4, failed=4)),
            ),
        )

    async def handle(self, request):
        """Return a local missing endpoint, a pooled match and one genuine orphan."""
        import httpx

        body = json.loads(request.content)
        self.assertEqual(body["service_tier"], "flex")
        self.calls.append(body)
        i = len(self.calls)
        self.active += 1
        self.peak = max(self.active, self.peak)
        await asyncio.sleep(0.003)
        self.active -= 1
        if self.fail:
            raise httpx.ReadTimeout("synthetic")
        if len(body["messages"]) == 3:
            content = "<|COMPLETE|>"
        elif "Same text" in body["messages"][0]["content"]:
            content = (
                '("entity"<|>A<|>PERSON<|>First)##("relationship"<|>A<|>B<|>Related<|>9)##'
                '("relationship"<|>A<|>C<|>Unknown<|>5)##<|COMPLETE|>'
                if i == 1
                else '("entity"<|>A<|>PERSON<|>Second)##("entity"<|>B<|>PERSON<|>Other)##<|COMPLETE|>'
            )
        else:
            content = "A summary."
        return httpx.Response(
            200,
            headers={"x-request-id": str(i)},
            json=dict(
                id=str(i),
                model=body["model"],
                created=1,
                object="chat.completion",
                service_tier="flex",
                choices=[
                    dict(index=0, message=dict(role="assistant", content=content), finish_reason="stop")
                ],
                usage=dict(
                    prompt_tokens=10,
                    completion_tokens=3,
                    total_tokens=13,
                    prompt_tokens_details=dict(cached_tokens=2, cache_write_tokens=3),
                    completion_tokens_details=dict(reasoning_tokens=1),
                ),
            ),
        )

    def pilot(self, resume=False):
        """Supply only the synthetic transport."""
        import httpx
        from src.evaluation.step17_pilot.__main__ import live

        return live(self.cfg, self.v2, resume, httpx.MockTransport(self.handle), predecessor=self.root)

    def test_population(self):
        """Equal content retains all occurrences and family membership."""
        from src.evaluation.step17_pilot import load_sample, draw, read

        sample = load_sample(self.root / "population")
        self.assertEqual(self.report["population"]["occurrences"], 44)
        self.assertEqual(len(sample), 40)
        self.assertEqual(len({x["unit_id"] for x in sample}), 1)
        self.assertEqual(len({x["parent"] for x in sample}), 40)
        for f in self.report["families"].values():
            self.assertEqual(f["sample"]["occurrences"], 10)
        rows = read(self.root / "population/occurrences.json")
        self.assertEqual(draw(rows), draw(rows[::-1]))

    def test_graph(self):
        """Native aggregation, summary, concurrency and post-merge orphan measurements."""
        result = self.pilot()
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["aggregation"]["removed"], 1)
        self.assertEqual(result["aggregation"]["families"]["ciroh_hub"]["resolved_elsewhere_edges"], 1)
        self.assertEqual(result["finalized"], dict(entities=2, relationships=1))
        self.assertEqual(len(self.calls), 81)
        self.assertEqual(self.peak, 4)
        self.assertEqual(result["usage"]["overall"]["cache_write_tokens"], 243)
        self.assertEqual(result["usage"]["overall"]["reasoning_tokens"], 81)
        with self.assertRaisesRegex(Exception, "already_completed"):
            self.pilot(True)

    def test_uncertain(self):
        """An ambiguous attempt cannot be retried even with explicit resume."""
        self.fail = True
        result = self.pilot()
        self.assertEqual(result["status"], "failed")
        n = len(self.calls)
        self.assertTrue(0 < n <= 4)
        with self.assertRaisesRegex(Exception, "prior_failure|ambiguous_dispatch"):
            self.pilot(True)
        self.assertEqual(len(self.calls), n)

    def test_restart(self):
        """Interrupt after paid stages, then replay without any extra HTTP requests."""
        from unittest.mock import AsyncMock

        with patch(
            "graphrag.index.workflows.finalize_graph.run_workflow",
            new=AsyncMock(side_effect=RuntimeError),
        ):
            result = self.pilot()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(len(self.calls), 81)
        with self.assertRaisesRegex(Exception, "explicit_resume_required"):
            self.pilot()
        result = self.pilot(True)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["replayed"], 81)
        self.assertEqual(len(self.calls), 81)

    def test_missing_receipt(self):
        """A dispatch marker alone blocks every call, including calls for other units."""
        self.fail = True
        self.pilot()
        for p in (self.v2 / "ledger").glob("*/*.receipt.json"):
            p.unlink()
        self.calls.clear()
        with self.assertRaisesRegex(Exception, "ambiguous_dispatch"):
            self.pilot(True)
        self.assertFalse(self.calls)

    def test_parent_diversity(self):
        """Take one occurrence per parent first, with a deterministic fallback for small strata."""
        from src.evaluation.step17_pilot import draw, read

        rows = read(self.root / "population/occurrences.json")
        for row in rows:
            row["parent"] = row["family"] + str(row["position"] % 3)
        picked = draw(rows)
        self.assertEqual(len(set(x["parent"] for x in picked)), 12)
        self.assertEqual(len(set(x["occurrence"] for x in picked)), 40)

    def test_tampered_selection(self):
        """Changing a selected occurrence cannot silently start a paid traversal."""
        (self.root / "population/selection.json").write_bytes(b"[]")
        with self.assertRaisesRegex(Exception, "v1_selection"):
            self.pilot()
        self.assertFalse(self.calls)

    def test_recovery(self):
        """Observe an extra exchange through the native stack with unchanged success usage."""
        from src.evaluation.step17_pilot.capacity import verify_v1
        from src.evaluation.step17_pilot import digest, read

        before = verify_v1(self.root)
        original = self.handle
        attempts = []

        async def once(req):
            """Reject only the first physical exchange."""
            attempts.append(req.headers["x-client-request-id"])
            if len(attempts) == 1:
                return rejection("first", after="80")
            return await original(req)

        with patch.object(self, "handle", once), patch(
            "src.evaluation.step17_pilot.draw", side_effect=AssertionError
        ):
            result = self.pilot()
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(before, verify_v1(self.root))
        counts = result["usage"]["overall"]
        self.assertEqual(
            (counts["dispatched"], counts["successful"], counts["capacity_rejections"]), (82, 81, 1)
        )
        self.assertEqual(counts["prompt_tokens"], 810)
        self.assertEqual(len(set(attempts)), 82)
        folder = next((self.v2 / "ledger").glob("*/initial-02.receipt.json")).parent
        first, second = [read(folder / f"initial-{n}.receipt.json") for n in ("01", "02")]
        self.assertEqual(first["request_sha256"], second["request_sha256"])
        self.assertEqual(first["retry_reason"], "flex_unavailable")
        self.assertGreater(first["delay_seconds"], 80)
        for n, r in zip(("01", "02"), (first, second)):
            self.assertEqual(digest(folder / f"initial-{n}.response.bin"), r["response_sha256"])
            self.assertEqual(digest(folder / f"initial-{n}.request.json"), r["request_sha256"])
            self.assertIn("elapsed_ms", r)

    def test_predecessor_gate(self):
        """Even a consistently rehashed different 429 must block v2 before creation."""
        from src.evaluation.step17_pilot import digest, read

        response = next((self.root / "ledger").glob("*/initial.response.bin"))
        response.write_bytes(rejection(1, code="rate_limit").content)
        path = response.with_name("initial.receipt.json")
        path.write_text(json.dumps(dict(read(path), response_sha256=digest(response))))
        with self.assertRaisesRegex(Exception, "v1_rejection"):
            self.pilot()
        self.assertFalse(self.v2.exists())
        self.assertFalse(self.calls)

    def journal(self, handler, name="test", *, hybrid=False):
        """Isolate journal-only summary tests from native extraction."""
        import httpx
        from src.evaluation.step17_pilot.journal import Journal

        folder = self.root / name
        folder.mkdir(exist_ok=True)
        journal = Journal(folder, httpx.MockTransport(handler), {}, hybrid=hybrid)
        journal.summary = True
        return journal

    def test_shared_gate(self):
        """A later worker must wait for an earlier worker's rejection."""
        from src.evaluation.step17_pilot.capacity import retry_after
        import httpx

        self.assertEqual(
            retry_after(httpx.Headers({"retry-after": "Thu, 01 Jan 1970 00:20:00 GMT"}), 1000), 200
        )
        times = []
        waiting = asyncio.Event()
        release = asyncio.Event()

        async def pause(halt, seconds):
            """Hold time steady until both workers are asleep."""
            if waiting.is_set():
                release.set()
                self.clock.now += seconds
            waiting.set()
            await release.wait()

        async def handler(req):
            """Record actual dispatch times across shared logical requests."""
            times.append(self.clock.now)
            if len(times) == 1:
                return rejection(1, after="75")
            return await self.handle(req)

        async def concurrent():
            """Start the second request with a cooldown already active."""
            journal = self.journal(handler)
            first = asyncio.create_task(journal.handle_async_request(request()))
            await waiting.wait()
            await asyncio.gather(first, journal.handle_async_request(request()))

        with patch("src.evaluation.step17_pilot.capacity.pause", pause):
            asyncio.run(asyncio.wait_for(concurrent(), 2))
        self.assertEqual(len(times), 3)
        self.assertGreater(min(times[1:]) - times[0], 75)

    def test_budget_restart(self):
        """A clean interruption retains remaining time and the six-retry limit."""
        from unittest.mock import AsyncMock

        times = []

        def reject(req):
            """Return distinct identifiable rejections."""
            times.append(self.clock.now)
            return rejection(len(times))

        with patch("src.evaluation.step17_pilot.capacity.pause", AsyncMock(side_effect=RuntimeError)):
            with self.assertRaises(RuntimeError):
                asyncio.run(self.journal(reject).handle_async_request(request()))
        self.clock.now += 5
        journal = self.journal(reject)
        with self.assertRaisesRegex(Exception, "flex_exhausted"):
            asyncio.run(journal.handle_async_request(request()))
        self.assertEqual(len(times), 7)
        for i, delay in enumerate((15, 30, 60, 120, 240, 300)):
            self.assertTrue(delay < times[i + 1] - times[i] <= delay + 1)
        counts = journal.accounting()["overall"]
        self.assertEqual((counts["capacity_rejections"], counts["exhausted"]), (7, 1))
        self.assertNotIn("prompt_tokens", counts)
        with self.assertRaisesRegex(Exception, "flex_exhausted"):
            self.journal(reject)
        next(journal.folder.glob("*/summary-01.response.bin")).write_bytes(b"{}")
        with self.assertRaisesRegex(Exception, "receipt_drift"):
            self.journal(reject)

    def test_no_other_retry(self):
        """Do not infer capacity from unrelated errors or incomplete evidence."""
        for i, response in enumerate(
            [
                rejection(None),
                rejection(1, 503),
                rejection(2, kind="quota"),
                rejection(3, code="rate_limit"),
            ]
        ):
            with self.subTest(i=i):
                journal = self.journal(lambda req: response, f"error-{i}")
                with self.assertRaisesRegex(Exception, "http_error"):
                    asyncio.run(journal.handle_async_request(request()))
                self.assertTrue(journal.stop)
                self.assertEqual(journal.accounting()["overall"]["dispatched"], 1)
                with self.assertRaisesRegex(Exception, "prior_failure"):
                    self.journal(self.handle, f"error-{i}")

    def test_fatal_peer(self):
        """A non-capacity error in flight wakes a sleeping peer without redispatch."""
        from src.evaluation.step17_smoke import Stop

        waiting = asyncio.Event()
        calls = []

        async def handler(req):
            """Let the second response trigger cooldown before the fatal reply."""
            calls.append(req)
            if len(calls) == 1:
                await waiting.wait()
                return rejection(1, code="quota")
            return rejection(2)

        async def pause(halt, seconds):
            """Only a stop can end this wait."""
            waiting.set()
            await halt.wait()

        async def concurrent():
            """Run both requests through the same gate."""
            journal = self.journal(handler)
            return await asyncio.gather(
                *(journal.handle_async_request(request()) for _ in range(2)), return_exceptions=True
            )

        with patch("src.evaluation.step17_pilot.capacity.pause", pause):
            outcomes = asyncio.run(asyncio.wait_for(concurrent(), 2))
        self.assertTrue(all(isinstance(x, Stop) for x in outcomes))
        self.assertEqual({str(x) for x in outcomes}, {"http_error", "dispatch_stopped"})
        self.assertEqual(len(calls), 2)

    async def success(self, req, tier=None):
        """Mirror the wire tier and keep the true payload for comparisons."""
        import httpx
        from src.evaluation.step17_smoke import ENDPOINT

        body = json.loads(req.content)
        self.assertEqual(int(req.headers["content-length"]), len(req.content))
        native = httpx.Request("POST", ENDPOINT, json=dict(body, service_tier="flex"))
        response = await self.handle(native)
        return httpx.Response(
            200,
            headers={"x-request-id": response.headers["x-request-id"]},
            json=dict(response.json(), service_tier=tier or body["service_tier"]),
        )

    def test_hybrid_probe(self):
        """Route peers directly to Standard during cooldown and a single outstanding probe."""
        tiers = []
        probing = asyncio.Event()
        release = asyncio.Event()

        async def handler(req):
            """Force a capacity rejection and hold the later probe open."""
            body = json.loads(req.content)
            tiers.append(body["service_tier"])
            self.assertEqual(dict(body, service_tier="flex"), json.loads(request().content))
            if len(tiers) == 1:
                return rejection(1, after="300")
            if len(tiers) == 4:
                probing.set()
                await release.wait()
            return await self.success(req)

        async def exercise():
            """Drive the gate through fallback, cooldown, probe and restoration."""
            journal = self.journal(handler, hybrid=True)
            await journal.handle_async_request(request())
            self.clock.now += 299
            await journal.handle_async_request(request())
            self.clock.now += 1
            probe = asyncio.create_task(journal.handle_async_request(request()))
            await probing.wait()
            await journal.handle_async_request(request())
            release.set()
            await probe
            await journal.handle_async_request(request())
            return journal.accounting()

        counts = asyncio.run(asyncio.wait_for(exercise(), 3))
        self.assertEqual(tiers, ["flex", "default", "default", "flex", "default", "flex"])
        self.assertEqual(counts["default/summary"]["prompt_tokens"], 30)
        self.assertEqual(counts["flex/summary"]["prompt_tokens"], 20)
        self.assertEqual(counts["flex"]["capacity_rejections"], 1)
        restored = self.journal(handler, hybrid=True)
        self.assertFalse(restored.hybrid.until)

        async def replay():
            """Replay all five logical requests, including Standard successes."""
            for _ in range(5):
                await restored.handle_async_request(request())

        asyncio.run(replay())
        self.assertEqual(restored.replayed, 5)
        self.assertEqual(len(tiers), 6)

    def test_hybrid_restart(self):
        """An interruption between rejection and fallback cannot repeat the Flex call."""
        from src.evaluation.step17_pilot.hybrid import Hybrid

        tiers = []

        async def handler(req):
            """Reject exactly the first attempt."""
            tiers.append(json.loads(req.content)["service_tier"])
            if len(tiers) == 1:
                return rejection("first", after="300")
            return await self.success(req)

        journal = self.journal(handler, hybrid=True)
        with patch.object(Hybrid, "route", side_effect=[("flex", "preferred"), RuntimeError]):
            with self.assertRaises(RuntimeError):
                asyncio.run(journal.handle_async_request(request()))
        resumed = self.journal(handler, hybrid=True)
        asyncio.run(resumed.handle_async_request(request()))
        asyncio.run(resumed.handle_async_request(request()))
        self.assertEqual(tiers, ["flex", "default", "default"])
        next(resumed.folder.glob("*/summary-02.request.json")).write_bytes(b"{}")
        with self.assertRaises(Exception):
            self.journal(handler, hybrid=True)

    def test_hybrid_fail_closed(self):
        """Block other errors, tier mismatches, failed fallback and uncertain dispatch."""
        import httpx

        for case in ("other", "wrong_flex", "wrong_default", "timeout", "default_rejected"):
            with self.subTest(case=case):
                tiers = []

                async def handler(req):
                    """Control the failure at each physical attempt."""
                    tiers.append(json.loads(req.content)["service_tier"])
                    if case == "other":
                        return rejection(1, kind="rate_limit")
                    if case == "wrong_flex":
                        return await self.success(req, "default")
                    if len(tiers) == 1:
                        return rejection(1, after="300")
                    if case == "timeout":
                        raise httpx.ReadTimeout("synthetic")
                    if case == "wrong_default":
                        return await self.success(req, "flex")
                    return rejection(2)

                journal = self.journal(handler, case, hybrid=True)
                with self.assertRaises(Exception):
                    asyncio.run(journal.handle_async_request(request()))
                self.assertEqual(
                    tiers, ["flex"] if case in ("other", "wrong_flex") else ["flex", "default"]
                )
                with self.assertRaisesRegex(Exception, "prior_failure"):
                    self.journal(handler, case, hybrid=True)

    def test_v2_inventory(self):
        """Reconstruct the historical dispatch pattern with invented messages and identifiers."""
        import httpx
        from src.evaluation.step17_pilot import digest
        from src.evaluation.step17_pilot.capacity import verify_v1, Cooldown
        from src.evaluation.step17_pilot.hybrid import verify_v2, SUCCESSES, REJECTIONS
        from src.evaluation.step17_pilot.journal import Journal, CURRENT
        from src.evaluation.step17_smoke import Guard, save, PARAMETERS, ENDPOINT

        ledger = self.v2 / "ledger"
        ledger.mkdir(parents=True)
        v1 = verify_v1(self.root)
        pop = digest(self.root / "population/population.json")
        save(
            ledger / "binding.json",
            dict(population=pop, predecessor=v1, versions=dict(graphrag="3.3.0")),
        )
        owners = {key: "test" for key, stage in SUCCESSES | set(REJECTIONS)}

        async def fixtures():
            """Write original-format exchanges using the single-attempt HTTP guard."""
            gate = Cooldown()
            for key in sorted(owners):
                folder = ledger / key
                folder.mkdir()

                async def handler(req):
                    """Return only the three planned successes."""
                    if (key, stage) in SUCCESSES:
                        return await self.success(req)
                    return rejection(f"{key}-{i}", after="300")

                guard = Guard(folder, httpx.MockTransport(handler))
                for stage in ("initial", "gleaning"):
                    messages = [dict(role="user", content="fixture")]
                    if stage == "gleaning" and guard.contents:
                        messages.extend(
                            [
                                dict(role="assistant", content=guard.contents[0]),
                                dict(role="user", content="more"),
                            ]
                        )
                    for i in range(1, REJECTIONS.get((key, stage), int((key, stage) in SUCCESSES)) + 1):
                        req = httpx.Request("POST", ENDPOINT, json=dict(PARAMETERS, messages=messages))
                        await guard.send_attempt(req, attempt=i, on_rejection=gate.rejected)

        with patch.object(Guard, "check_extraction"):
            asyncio.run(fixtures())
        result = self.v2 / "attempts" / "first"
        result.mkdir(parents=True)
        usage = Journal(ledger, None, owners, archive=True).accounting()
        save(result / "result.json", dict(status="failed", completed_units=1, replayed=0, usage=usage))
        archive, pins = verify_v2(self.v2, v1, pop, owners)
        self.assertEqual(len(pins), 114)
        target = self.root / "v3"
        target.mkdir()
        journal = Journal(target, None, owners, hybrid=True, source=archive)

        async def replay():
            """Use no underlying transport at all."""
            for key, stage in [("7", "initial"), ("7", "gleaning"), ("190", "initial")]:
                CURRENT.set(key)
                if stage == "initial":
                    journal.register(key, None)
                prefix = archive.pending[ledger / key / stage]
                response = await journal.handle_async_request(
                    httpx.Request(
                        "POST", ENDPOINT, content=prefix.with_suffix(".request.json").read_bytes()
                    )
                )
                self.assertEqual(response.content, prefix.with_suffix(".response.bin").read_bytes())

        with patch.object(Guard, "check_extraction"):
            asyncio.run(replay())
        self.assertEqual(len(journal.recovered), 3)
        self.assertFalse(journal.accounting())
        self.assertEqual(verify_v2(self.v2, v1, pop, owners)[1], pins)
        (ledger / "7/initial-01.response.bin").write_bytes(b"{}")
        with self.assertRaisesRegex(Exception, "receipt_drift"):
            verify_v2(self.v2, v1, pop, owners)

    def test_native_hybrid(self):
        """Exercise native GraphRAG with three imported responses and a real tier transition."""
        import httpx
        from src.evaluation.step17_pilot import read
        from src.evaluation.step17_pilot.__main__ import live
        from src.evaluation.step17_pilot.journal import Journal

        self.assertEqual(self.pilot()["status"], "ok")
        sample = read(self.root / "population/selection.json")
        owners = {str(row["position"]): row["family"] for row in sample}
        ledger = self.v2 / "ledger"
        archive = Journal(ledger, None, owners, archive=True)
        first, second = list(owners)[:2]
        keys = [ledger / first / "initial", ledger / first / "gleaning", ledger / second / "initial"]
        archive.pending = {key: archive.pending[key] for key in keys}
        tiers = []

        async def handler(req):
            """Only the first new Flex call fails. Cooldown covers the remaining run."""
            tiers.append(json.loads(req.content)["service_tier"])
            if len(tiers) == 1:
                return rejection(1, after="300")
            return await self.success(req)

        with patch("src.evaluation.step17_pilot.hybrid.verify_v2", return_value=(archive, {})):
            result = live(
                self.cfg,
                self.root / "v3",
                False,
                httpx.MockTransport(handler),
                predecessor=self.root,
                recovery=self.v2,
            )
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["v2_replayed"], 3)
        self.assertEqual(result["completed_units"], 40)
        self.assertEqual(tiers, ["flex"] + ["default"] * 78)
        for stage, total in [("initial", 38), ("gleaning", 39), ("summary", 1)]:
            self.assertEqual(result["usage"]["default/" + stage]["successful"], total)
        self.assertEqual(result["usage"]["overall"]["prompt_tokens"], 780)
        self.assertEqual(result["finalized"], dict(entities=2, relationships=1))

    def test_opt_in(self):
        """Refuse v3 before any credential lookup without the explicit opt-in."""
        from src.evaluation.step17_pilot.__main__ import main

        with patch("sys.argv", ["pilot", "pilot", "--live"]), self.assertRaises(SystemExit) as error:
            main()
        self.assertEqual(error.exception.code, 2)

    def test_rejected_probe(self):
        """A rejected probe renews the cooldown, including across a restart."""
        tiers = []

        async def handler(req):
            """Reject both the preferred Flex attempt and its next probe."""
            tiers.append(json.loads(req.content)["service_tier"])
            if tiers[-1] == "flex":
                return rejection(len(tiers), after="30")
            return await self.success(req)

        journal = self.journal(handler, hybrid=True)
        asyncio.run(journal.handle_async_request(request()))
        self.clock.now += 31
        asyncio.run(journal.handle_async_request(request()))
        restored = self.journal(handler, hybrid=True)
        for _ in range(3):
            asyncio.run(restored.handle_async_request(request()))
        self.assertEqual(tiers, ["flex", "default", "flex", "default", "default"])
        self.assertEqual(restored.replayed, 2)
        next(restored.folder.glob("*/summary-02.receipt.json")).unlink()
        with self.assertRaisesRegex(Exception, "ambiguous_dispatch"):
            self.journal(handler, hybrid=True)
