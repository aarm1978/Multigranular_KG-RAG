# R2.1 — retrospective Publications scope binding

This researcher-authorized production amendment follows extended Order 50 v1
and precedes R3. Formal extraction evaluation, human judgments and the
experimental closure remain frozen. Report these results separately from
the original experiment. No new provider calls or semantic sampling occurred.

## Rule and lineage

`publications-endpoint-scope/1.0.0` scans one outcome per v2 request,
including the final terminal delivery. A rejected edge qualifies only when
its sole finding is V8 RELATION_SCOPE_MISMATCH on its own relationScope.
The native V7 resolver must independently identify both authorized endpoints.
A deterministic reference requires one matching endpoint and matching
bound artifact ID. A local candidate must be unique, validated and explicitly
owned by the source artifact. Provisional external ownership, V7 conflicts,
inactive nodes, other validation failures and ambiguous references cannot
supply a correction. Labels play no role.

Equal owners imply intra_source and unequal owners imply inter_source.
The native finding must agree with that derivation and the original model
field must match the recorded observation. For affected requests the builder
reproduces the original parser, endpoint and evidence binding, validation
and usable result using the original provider output and ontology 0.1.5.
Only the bound envelope's relationScope changes. The original parsed
document remains available. Native V1–V12 validation, usable projection,
production acceptance and unresolved identity checks apply again.
Unexpected changes to accepted records or unresolved identities abort the build.

The v3 ledger retains unchanged rows verbatim. Each changed row links to
its v2 predecessor. The replacement selection records the delivery number,
original validation hash, initial finding, authored and derived values,
owner IDs and native replay. Delivery and semantic attempt numbers remain
distinct. The v3 reader is `src.evaluation.publications_scope.iter_selected()`.

## Observed results

| Publications | v2 | v3 |
|---|---:|---:|
| Logical requests | 11,549 | 11,549 |
| Processable | 11,548 | 11,549 |
| Valid | 10,887 | 10,891 |
| Partially valid | 661 | 658 |
| Terminal | 1 | 0 |
| Fully covered owners | 227 | 228 |
| Covered routed units | 4,170 | 4,171 |
| Accepted node occurrences | 193,102 | 193,102 |
| Accepted edge occurrences | 94,282 | 94,286 |
| Unresolved identity records | 5 | 5 |

Three inter_source to intra_source corrections produced two usesModel
edges and one mentionsModel edge. Each displaced a derived D-26 mentions
edge on the same directed graph endpoints. One intra_source to inter_source
correction produced a mentionsDataset assertion. An existing usesDataset
from another request takes precedence on that exact pair. The weaker
assertion and its separate evidence remain in Publications v3 and the
private Order 50 scope-delta.json. Its evidence does not support an
additional use assertion. The delta also archives the displaced derivations.

Comparison of the two serialized snapshots found all 226,500 nodes and
356,072 shared edges unchanged, three removals and three additions.
The extended snapshot retains 356,075 edges, including 224,578 derived
edges. The prior native provenance stream is an exact prefix of its successor.
All retained derivation records remain byte-identical. No global precedence
pass, downstream deduplication or alignment was performed.

## Private authorities and verification

Under `var/study2_step13/` the SHA-256 values are

| Artifact | SHA-256 |
|---|---|
| publications-extended/v3/manifest.json | `88fbc0bcb7b8bf0b63dd781d1c60e3f63009b7e48d2851e38a7d0562a4311b4a` |
| order50-extended/v2/manifest.json | `b276aa0a2ae1e97ac2cf6b198cc3bbc71276f06d03bea79532051ffc6bc9231d` |
| order50-extended/v2/snapshot.json | `3ee25c24f2c3ad07a859d5515a892d6ee5de617a67cae49e9c723d36c9ae53b6` |

From the repository root with the private inputs and Git history available,
run the following in the multigranular-kg environment.

```bash
python -B -m src.evaluation.publications_scope_order50 verify
python -B -m unittest -b tests.test_publications_scope tests.test_publications_order50 tests.test_publications_terminal_recovery
```

Verification rebuilds in temporary storage and compares every generated
file. Reserve about 1.5 GiB of temporary space. Use the same module with
`build` for a fresh destination only. The builder can resume from the
pinned v3 manifest and refuses to overwrite an existing Order 50.
