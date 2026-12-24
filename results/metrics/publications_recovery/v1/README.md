# R6 · Publications recovery downstream measurements v1

These results use the four R5 packages accepted at `0002399a`. The aggregate
JSON files bind the inputs and implementation by SHA-256. Historical reports,
human judgments and experimental populations retain their original scope.

## Closed recovery

The [closure record](closure.json) binds the approved outcomes, per-question
counts, changed fields, original protocol, terminal artifacts and RDF output
hashes. Its SHA-256 is `0e5422ecded215166088718f52ca711dffe43af3651e0014064bc5c9250e065e`.
The [original protocol](../../../../docs/study2_step16_competency_questions.md)
keeps representation support separate from observed instance evidence.

Verify the existing record from the repository root with
`python -B -m src.evaluation.recovery_closure verify`. This reads files only,
including a byte hash of the 6.6 GiB dataset. Keep both databases and
consumer configuration unchanged. No further execution is required.

## R6.1 · Structural results

**Full KG CR 0.968412** (212,040 → 205,342, down 6,698 or 3.159%) and
**pooled eight-class CR 0.479526** (12,821 → 6,148, down 6,673 or 52.047%)
agree across Orders 60 and 70. The eight classes account for 6.047% of the
baseline and 99.627% of the reduction. Class reductions range from 4.065%
for Workflow to 59.162% for ProcessBasedModel. The remaining classes
contribute 25 reductions. All 203,606 unmapped representatives and 1,736
canonical groups count once each.

The [trajectory](structure.md) and [counts](structure.json) give the two
views under the retrospective v1.1.0 policy. Orders 10–40 retain the accepted
measurements. The recovery recalculates Orders 50–70. The 537 added source
links and 208 evidence links to 58 new EvidenceSpan nodes affect the physical
graph. They leave the Order 55 identity population fixed.

## R6.2 · Representation checks

The [comparison](representations.json) counts graph records by stable ID
before serialization. Recovery adds 10,318 nodes and retires 87, including
159 new canonical IDs and 80 superseded IDs. It adds 19,137 edges, retires
927 and changes 192 retained edge records. Every projection gets the new
manifest and provenance pointers. Load only the recovered graph, including
its complete inventory of 216 typed relationships. This respects the
excluded gap at historical line 118 and earlier holds and removals.

The offline projection checked all 213,834 nodes and 350,700 edges, 737,618
literal occurrences, 214,607 graph paths and 150 bridges. The RDF smoke test
round-tripped 32,473 quads across 641 nodes and 366 edges including all
typed relationships. The researcher subsequently built and independently parsed all 18,446,890
quads, including 593,343 supports, 739,277 evidence items and 169 review
evidence items. The isolated Neo4j load and exhaustive readback verified the
same node and edge populations, all four families, 1,736 canonicals, three
reused typed assertions and zero isolates. The RDF counts and literal
occurrences have different units. Readback preserved 86 authority-only
bindings and 818 reused source supports.

## R6.3 · Dependent evaluations

The [fact report](facts.md) and [aggregate counts](facts.json) preserve all
eight original search definitions. FR-01 gains 127 fully traceable tuples
and 11 complete paper anchors. FR-03 remains empty under its joint ownership
rule even though E-13 now finds 19 papers with independent test and support
branches, up from 16. FR-07 retains 94 curated tuples. In the separate external
comparison three keys leave and three enter among 103 tuples.

All 43 documentary pairs retain their logical keys, parallel assertions,
companion citations, directed evidence and identity paths. The reconstructed
index changes provenance bindings. The original classifications remain in the
[accepted review](../../fact_recoverability/documentary.json). Only the exact
E-12 generation witness qualifies for its prior confirmation in this replay.

### Recovered competency evaluation

All 25 applicable questions executed successfully. The 15 complete, five
partial and two empty observations were retained. Three pending observations
received separate researcher dispositions. E-15 remains excluded.

| Final outcome | Count | Question numbers |
|---|---:|---|
| Complete | 17 | 01, 02, 04, 05, 08, 09, 10, 12, 13, 14, 17, 18, 19, 20, 21, 23, 24 |
| Partial | 6 | 06, 11, 16, 22, 25, 26 |
| Empty | 2 | 03, 07 |

- **E-12 Complete.** Case 05 retains explicit documentation of catalog
  generation by the repository. This establishes one example without
  verifying execution or the other nine assertions.
- **E-16 Partial.** Seven of 17 generic NWM referents have paper use.
  None has a qualifying implementation or describing page. Keep the 33
  release and 61 unresolved referents separate, allowing overlap. Preserve
  the 39-member hold and withheld relations. Downloading or processing
  output cannot establish implementation.
- **E-18 Complete.** Both case 02 prose assertions survive in GEE_Workshop.
  The changed XGBoost canonical membership leaves the function and algorithm
  evidence intact. This does not establish that the function implements
  XGBoost. The researcher approved the recovered case independently.
- **E-25 Partial.** The model membership changed. No shared model–parameter
  or calibrated range candidate qualified.
- **E-09, E-14 and E-24 Complete** retain the scope flags on 55 pages,
  three page-attribution flags and 511 ambiguous value paths respectively.
  E-24 has 235 qualifying models.

The seven comparable offline checks agree with the recovered Cypher counts.
E-01 complete papers increased from 199 to 210 and E-13 from 16 to 19.
The final outcome totals match the historical totals despite changed counts
and witnesses. Completion establishes the operational criterion only. Empty
means no qualifying match. Neither implies corpus coverage, extraction recall
or QA accuracy. The [fact report](facts.md) records the earlier offline stage.

The [frozen GraphRAG baseline](../../step17_3/v1/README.md) already covers
all 228 publications among 563 parents. Only the Order 70 side changes.
GraphRAG has 54,505 nodes, 242,317 edges and ID 10.891551. Recovered Order 70
has ID 4.818626 and RR 1.699356. GraphRAG RR is unavailable. This descriptive
comparison requires no new extraction, indexing or provider work.

## Original execution procedure (already completed)

Use the existing multigranular-kg Python 3.12 environment with RDFLib 7.6.0,
the Neo4j driver and the private R5, historical and review inputs. Run serially
from the repository root. Allow several GiB of free RAM for snapshots and
indexes. The private ledgers live under
`var/study2_step17/publications-recovery/v1/`. Build and plan compare any
existing files byte for byte. With existing ledgers the verification commands
alone suffice.

```bash
(
  set -e
  python -B -m src.evaluation.recovery_structure build
  python -B -m src.evaluation.recovery_structure verify
  python -B -m src.assembly.recovery_representation plan
  python -B -m src.assembly.recovery_representation verify-plan
  python -B -m src.assembly.recovery_representation projection
  python -B -m src.evaluation.recovery_evaluation build
  python -B -m src.evaluation.recovery_evaluation verify
)
```

`transition.json` lists exact record changes and canonical replacements.
`witnesses.json` contains the pattern witnesses, documentary alternatives,
examples and changed question bindings. Its qualifier examples preserve the
original execution-time distinction between traceability and interpretation.

### Full RDF export (completed)

Budget about 10 GiB free for the separate package, based on the 6.3 GiB
historical dataset. The writer stages and renames a fresh directory. The
independent parser checks every block, named graph, support, literal and hash.
On a completed build run only the second command.

```bash
python -B -m src.assembly.recovery_representation rdf-build &&
python -B -m src.assembly.recovery_representation rdf-verify
```

Destination is `var/study2_step15/rdf-extended/v1/`. The historical export
and ontology stay fixed.

### Isolated database load (completed)

The following commands document the completed run. Do not rerun against either existing database. A fresh reproduction requires a dedicated empty database named
`multigranularkgrecovery`, with enough space for a second full store,
constraints and transaction logs. Use an isolated instance if the existing
deployment cannot host another named database. Configure the existing Neo4j
connection variables for that instance and restrict write access to staging.
Quiesce other writers. Keep the old store and consumer configuration intact.

```bash
(
  set -e
  export NEO4J_DB=multigranularkgrecovery
  python -B -m src.assembly.recovery_representation stage --execute
  python -B -m src.assembly.recovery_representation readback --execute
  python -B -m src.evaluation.recovery_evaluation competency --execute
)
```

Stage checks the actual database name, rejects foreign or conflicting records
before schema writes and can resume an exact partial load. It verifies
constraints, labels, IDs, directions, endpoints, every property and ordered
support, and documentary paths. Readback repeats verification independently.
The read-only competency command verifies the database again and checks the
overlapping path counts against the offline run. Inspect private
`readback.json` and `competency.json`, including the review list. On failure
leave consumers on the old database. Switch consumers and their manifest
binding together only after review. Roll back by restoring the original
connection and manifest. No command deletes a database or rewrites the
historical one.
