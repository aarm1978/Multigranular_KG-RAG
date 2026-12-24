# R4.12 · Publications recovery relation closure

R5 should consume `var/study2_step14/relation-final-extension/v1/relations.jsonl`
as the complete directed inventory alongside R4.10 identity scopes. Appending
it to historical production would duplicate records and restore an excluded
relationship. The private manifest SHA-256 is
`f442cc9f5f399cdb5ed9482358dd8d53f5bf7f2ce91aa963b1431667e3e77f64`.

The offline replay verifies the collected R4.11 Batch, original request
bindings and validation receipts. Step 14 final alignment resolves case-local
citations and checks original witnesses, direction and v0.1.9 signatures
against the Order 55 and R4.10 crosswalk. Witness counts and evidence scope
use distinct representatives. Original citations remain available.

- All 36 judgments from 23 responses passed. The 23 positive predictions
  comprise 15 reconfirmations, seven new automatic predictions and one hold.
  Five gaps and eight abstentions remain in `judgments.jsonl`.
- R411-0005/P2 excludes historical line 118 (HydroShare hasComponent HydroShare
  REST API) from updated production. R411-0018/P1 preserves a version
  prediction under the Paper 38 E158 mixed-scope hold. Lines 8 and 221 stand.
- `historical-lineage.jsonl` preserves all 221 original records, directed
  projections, evidence and dispositions. Four removals and seven prior
  holds remain excluded. Ten reassessed relationships were originally
  sampled. Human judgments remain confined to their frozen objects.

The 194 unchanged, 15 reconfirmed and seven new relationships yield
216 unique directed, nonself records (128 hasComponent, 80 isVersionOf,
8 isVariantOf). No identities, graphs or evaluation results were changed.

Use the Step 14 environment from the repository root. Build only when the
output directory is absent. Verification checks sealed inputs and outputs.

```sh
python -B -m src.evaluation.publications_relation_closure build
python -B -m src.evaluation.publications_relation_closure verify
```
