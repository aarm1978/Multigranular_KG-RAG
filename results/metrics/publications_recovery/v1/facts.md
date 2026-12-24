# Recovered directed fact searches

| Pattern | Prior | Physical | Counted | Logical | Complete / eligible | Full trace | Confirmed / unreviewed | Added | Lost | Changed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FR-01 | 2898 | 3025 | 3025 | 3025 | 210 / 225 | 3025 | 0 / 3025 | 127 | 0 | 0 |
| FR-02 | 40 | 40 | 40 | 40 | 17 / 225 | 40 | 0 / 40 | 0 | 0 | 0 |
| FR-03 | 0 | 0 | 0 | 0 | 0 / 64 | 0 | 0 / 0 | 0 | 0 | 0 |
| FR-04 | 23 | 24 | 23 | 23 | 18 / 215 | 23 | 0 / 23 | 0 | 0 | 0 |
| FR-05 | 10 | 10 | 10 | 10 | 9 / 9 | 10 | 1 / 9 | 0 | 0 | 0 |
| FR-06 | 10 | 10 | 10 | 10 | 8 / 8 | 10 | 0 / 10 | 0 | 0 | 0 |
| FR-07 | 94 | 94 | 94 | 94 | 13 / 185 | 94 | 0 / 94 | 0 | 0 | 0 |
| FR-08 | 0 | 0 | 0 | 0 | 0 / 225 | 0 | 0 / 0 | 0 | 0 | 0 |

Counts describe stored paths. No recall or absence inference follows. Changes use the original counting key and compare the selected witness. FR-05 and FR-06 condition entry on the target relation. Historical review labels remain scoped to their original objects.

Confirmation follows the original execution rules, including only exact prior evidence. The complementary documentary classifications remain separate. The [aggregate JSON](facts.json) supplies branch counts, support levels, units, protocol hashes and scope limits for every pattern.

## Documentary review

- FR-04 has 23 unchanged.
- FR-05 has 10 unchanged.
- FR-06 has 10 unchanged.

## Competency questions

Changed example bindings or records affect E-18, E-25. Offline path counts differ for E-01, E-13. The full Cypher replay and review of changed witnesses remain separate.

Recheck E-18 readback 02 against the recovered identity paths.

Reproduce from the repository root with `python -B -m src.evaluation.recovery_evaluation build` and check with `python -B -m src.evaluation.recovery_evaluation verify`.
