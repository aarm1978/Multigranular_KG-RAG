# Study 2 metrics

## Current reports

- [Intrinsic evaluation](study2_intrinsic_evaluation.md) integrates the accepted structural revision with competency questions, extraction, human review, alignment and evidence limits.
- [Structural trajectory](study2_structural_trajectory.md) reports both views across eight orders, sensitivity, full and pooled consolidation, class breakdowns and provenance.

Step 17.1 is accepted. Step 17 remains open for fact recoverability (17.2) and then GraphRAG structural characterization (17.3).

## Reproduction and evidence

Run `python -B -m src.evaluation.study2_structural_report` from the repository root to verify the structural report byte for byte. Add `--write` to regenerate only that report. The [generator](../../src/evaluation/study2_structural_report.py) reads the [accepted aggregate](step17_1/v1.1.0/trajectory.json), [policy](../../configs/study2_step17/step17_attribute_policy_v1_1.json) and [historical measurement records](snapshots/) without loading graphs.

See the [Step 17.1 measurement tables](step17_1/v1.1.0/trajectory.md), [competency evidence](competency_questions/README.md) and [evaluation decisions](../../docs/evaluation_decisions.md). The [original trajectory](trajectory.md) and [Step 16 synthesis](study2_step16_intrinsic_evaluation.md) preserve the historical attribute policy and results.
