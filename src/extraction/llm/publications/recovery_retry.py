"""Researcher-authorized Section 8.2 exception for one final recovery attempt."""
from __future__ import annotations

import base64
from functools import partial
from http.client import HTTPSConnection
from types import SimpleNamespace

from . import publication_semantic_pipeline as pipeline
from .recovery_plan import MODEL, base, canonical_json, require, sha

RID = "publication-recovery-7f8290ac18ff1a167d0c924e"
PARENT = "24dd1dea093f2eb6473bca1d02e389f92568d05ee33717fd97b760ad334ef65f"
ORIGINAL = "1ee57f465ff32ed3e582ffed3a7fc7e7c2524d29bb56efa75db1f0ffcc766a63"
FIRST = "a1944e5ad1ec308397bbcd0cd30262fbf9371c6008a246e5f6282cf8dc8ad0f2"
BODY = "7cf4eec1af88a06bae793137bd874a9983f3b58f99ed68f54d2357df34d1a407"
SECOND = "4158d523a9f8fc5ecdb84fd701d730934bbb5caf19e1af2b61a62d770ddfad0f"
PREPARED = "6fecdc96208408a91ee8dddc8e83d934fcb7167d8f86cafabb7b777323234b3a"
LIMIT = 128000
TIMEOUT = 1800


def bundle(original: dict, prior: dict) -> dict:
    """Pin the complete first bundle and outcome, including the authentic partial response."""
    require(
        sha(canonical_json(original) + b"\n") == ORIGINAL and sha(canonical_json(prior) + b"\n") == FIRST,
        "UNAUTHORIZED_RETRY_INPUT",
    )
    first = prior["attempt"]
    response = first["providerFailure"]["providerResponse"]
    require(
        original["binding"]["requestID"] == RID
        and prior["retryEligible"]
        and not prior["processable"]
        and first["attemptNumber"] == 1
        and first["maxOutputTokens"] == 32768
        and response["incomplete_details"]["reason"] == "max_output_tokens"
        and response["usage"]["output_tokens"] == 32768,
        "UNAUTHORIZED_RETRY",
    )
    body = dict(original["body"], max_output_tokens=LIMIT)
    require(
        sha(canonical_json(original["body"])) == original["binding"]["providerEnvelopeSha256"] == BODY
        and sha(canonical_json(body)) == SECOND,
        "BUDGET_ONLY",
    )
    exception = dict(
        policy=base.acceptance.POLICY_ID,
        section="8.2",
        authorization="researcher one-request final attempt",
        requestID=RID,
        attemptNumber=2,
        originalBudget=32768,
        maxOutputTokens=LIMIT,
        originalBundleSha256=ORIGINAL,
        originalOutcomeSha256=FIRST,
        originalBodySha256=BODY,
        retryBodySha256=SECOND,
        firstDelivery=prior["delivery"],
        transport="synchronous",
        timeoutSeconds=TIMEOUT,
    )
    binding = dict(
        original["binding"],
        providerEnvelopeSha256=SECOND,
        productionModelProvenance=dict(
            original["binding"]["productionModelProvenance"], transport="synchronous"
        ),
    )
    return dict(
        original,
        body=body,
        binding=binding,
        first=first,
        generationBudgetException=exception,
        sizing=dict(envelopeBytes=len(canonical_json(body)), outputTokenCeiling=LIMIT),
    )


def post(key: str, body: bytes) -> bytes:
    """Use one direct HTTPS POST, with no redirect, credential discovery or automatic retry."""
    require(sha(body) == SECOND, "UNAUTHORIZED_PROVIDER_BODY")
    connection = HTTPSConnection("api.openai.com", timeout=TIMEOUT)
    try:
        connection.request(
            "POST",
            "/v1/responses",
            body,
            {"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        response = connection.getresponse()
        payload = response.read()
        if response.status != 200:
            raise base.provider.OpenAIHTTPError(dict(httpStatus=response.status, bodySha256=sha(payload)))
        return payload
    finally:
        connection.close()


def process(a, p: dict, response: dict) -> dict:
    """Run the frozen semantic pipeline in an isolated namespace with the authorized budget pair."""
    require(
        sha(canonical_json(p["body"])) == SECOND and p["request"]["requestID"] == RID,
        "UNAUTHORIZED_PROVIDER_BODY",
    )
    require(sha(canonical_json(p) + b"\n") == PREPARED, "RETRY_BUNDLE_DRIFT")
    paired = a.paired
    policy = base.acceptance
    provider = base.provider
    first = p["first"]
    original = policy._attempt_identity(first)
    identities = (original, dict(original, maxOutputTokens=LIMIT))

    def authorized_pair(attempt: dict) -> tuple:
        """Validate each complete identity against its own slot without editing either attempt."""
        number = attempt["attemptNumber"]
        require(
            number in (1, 2) and policy._attempt_identity(attempt) == identities[number - 1],
            "ATTEMPT_IDENTITY_DRIFT",
        )
        return identities

    controller = paired.rebind(policy.run_attempt_controller, _attempt_identity=authorized_pair)
    bind = paired.rebind(pipeline.bind_response_metadata, REQUESTED_MODEL=MODEL)
    semantic = paired.rebind(
        pipeline.semantic_attempt, bind_response_metadata=partial(bind, max_output_tokens=LIMIT)
    )
    runner = paired.rebind(
        a.stream.old.native.execute_with_provider_fixture,
        REQUESTED_MODEL=MODEL,
        MAX_OUTPUT_TOKENS=LIMIT,
        semantic_pipeline=SimpleNamespace(semantic_attempt=semantic),
        run_attempt_controller=controller,
    )
    require(
        response.get("model") == MODEL
        and response.get("service_tier") == "default"
        and response.get("max_output_tokens", LIMIT) == LIMIT,
        "RETRY_RESPONSE_DRIFT",
    )
    cost = paired.usage_cost(response, base.PRICING)
    require(cost["estimatedUSD"] is not None, "UNKNOWN_USAGE")
    try:
        raw = provider.extract_model_output(response)
    except provider.OpenAIProviderError:
        raw = None
    metadata = provider.provider_response_record(response, p["body"], raw)
    validate = paired.rebind(provider.validate_provider_response, REQUESTED_MODEL=MODEL)

    def recorded(body: dict, budget: int) -> dict:
        """Supply only the stored second response to the native attempt runner."""
        require(body == p["body"] and budget == LIMIT, "ATTEMPT_BODY_DRIFT")
        try:
            validate(response)
            require(raw is not None, "MODEL_OUTPUT_UNAVAILABLE")
        except ValueError as exc:
            raise provider.OpenAIProviderResponseError(str(exc), response, metadata) from None
        return dict(rawOutput=raw, providerResponse=response, providerMetadata=metadata)

    result = runner(dict(p, providerInput=p["providerInput"].encode()), recorded, initial_attempt=first)
    selection = result["attemptSelection"]
    attempts = selection["attempts"]
    require(
        len(attempts) == 2 and attempts[0] == first and selection["selectedAttemptNumber"] in (2, None),
        "ATTEMPT_SELECTION_DRIFT",
    )
    attempt = attempts[1]
    validation = attempt["validation"]
    ok = (
        selection["selectedAttemptNumber"] == 2
        and validation.get("envelopeStatus") not in ("invalid", "processing_failed")
        and not any(f.get("severity") == "error" for f in validation.get("globalFindings", []))
    )
    outcome = dict(
        attempt=attempt,
        productionResult=result,
        processable=ok,
        retryEligible=False,
        generationBudgetException=p["generationBudgetException"],
        delivery=dict(
            transport="synchronous",
            responseID=response.get("id"),
            providerMetadata=metadata,
            pricing=base.PRICING,
            cost=cost,
            disposition="processed" if ok else "held",
        ),
    )
    base.verify_outcome(
        p,
        dict(providerResponse=response, rawModelOutputBase64=base64.b64encode(raw or b"").decode()),
        outcome,
        2,
    )
    return outcome
