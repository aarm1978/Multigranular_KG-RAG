# Study 2 metrics

Start with the [Study 2 final results inventory](../../docs/STUDY2_FINAL_RESULTS_INVENTORY.md) for accepted findings, denominators and interpretation limits.

## Current reports

- [Intrinsic evaluation](study2_intrinsic_evaluation.md) integrates the accepted structural revision with competency questions, extraction, human review, alignment and evidence limits.
- [Structural trajectory](study2_structural_trajectory.md) reports both views across eight orders, sensitivity, full and pooled consolidation, class breakdowns and provenance.
- [Fact recoverability](fact_recoverability/README.md) reports eight directed searches, eligible anchors, assertion traceability and evidence limits. See the [approved documentary counts](fact_recoverability/documentary.json), [original structural observations](fact_recoverability/results.json) and [approved protocol](../../docs/study2_step17_2_fact_recoverability_v1.md).
- [GraphRAG structural characterization](step17_3/v1/README.md) compares both full graphs and explains the unavailable native GraphRAG RR. The [versioned aggregate](step17_3/v1/results.json) includes integrity checks, counting rules and input hashes.

Steps 17.1, 17.2, 17.3 and Step 17 are CLOSED and ACCEPTED. Study 2 experimental and technical work is COMPLETE. Step 18 remains pending for manuscript preparation and Study 3 handoff. GraphRAG manuscript inclusion remains undecided.

## Reproduction and evidence

Run `python -B -m src.evaluation.study2_structural_report` from the repository root to verify the structural report byte for byte. Add `--write` to regenerate only that report. The [generator](../../src/evaluation/study2_structural_report.py) reads the [accepted aggregate](step17_1/v1.1.0/trajectory.json), [policy](../../configs/study2_step17/step17_attribute_policy_v1_1.json) and [historical measurement records](snapshots/) without loading graphs.

See the [Step 17.1 measurement tables](step17_1/v1.1.0/trajectory.md), [competency evidence](competency_questions/README.md) and [evaluation decisions](../../docs/evaluation_decisions.md). The [original trajectory](trajectory.md) and [Step 16 synthesis](study2_step16_intrinsic_evaluation.md) preserve the historical attribute policy and results.
