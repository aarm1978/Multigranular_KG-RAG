# Study 2 Step 17 · Standard extraction configuration

Offline contract fixture. **Hold paid execution** until the response and coverage checks below are in place.

Use the native settings loader with this directory as the configuration root. It changes the working directory before resolving storage paths. Supply `GRAPHRAG_API_KEY` externally and a fresh single-component `GRAPHRAG_RUN_ID` for each independent run. Keep resolved configuration, cache and logs private. The loader does not guarantee a fresh destination. Preserve the complete output after `finalize_graph`.

The accepted v1 input directory supplies only `documents.jsonl`. Before paid work verify its pin and reconcile every loaded ID, title and text against the immutable interchange. The native reader can skip malformed lines. The Standard workflow prefix uses package prompts, default entity types and one gleaning. The summary prompt requests length 500 with a 4,000-token input budget. Neither sets an HTTP output-token cap.

## Offline verification

From the repository root with cached o200k_base assets, run

```sh
micromamba run -n graphrag-baseline python -B -m unittest discover -s tests -p test_step17_graphrag_config.py
```

Verified with GraphRAG, graphrag-llm and graphrag-chunking 3.3.0, LiteLLM 1.100.1, OpenAI 2.54.0, HTTPX 0.29.0 and tiktoken 0.14.0. Recheck the serialized request after dependency changes. The test uses synthetic credentials and mock HTTP responses.

## Compatibility limits

LiteLLM rejects reasoning effort for this model under strict parameter validation without the explicit allowed parameter. The override forwards it without proving provider support. The configuration requests Flex on every completion, uses a 900-second HTTP timeout per phase and disables automatic retries at all three layers. No alternate model or tier is configured.

Native settings alone cannot enforce the returned tier. Before production require outbound Flex, verify the reported tier on every response before accepting or caching it, and halt on missing or different tiers. A response check cannot reverse charges. Verify actual model, endpoint and Flex entitlement separately. Reject truncated completions and reconcile failed calls independently of graph yield. The native extractor can return empty frames on failure. No production runner or billing guard is included here.
