# Publications recovery R5 · offline Orders 60 and 70

Use Python 3.12 in the existing multigranular-kg environment from the repository
root, with the original private authorities, documents and recovery inputs.
The packages occupy about 4 GiB together. Allow 6–8 GiB free for a fresh run
including SQLite and verification scratch space. Run stages serially on a
machine with several GiB of available RAM. Verification rebuilds the first
two packages in temporary storage and replays both derivatives against
their parents. SQLite byte reproducibility assumes the same runtime.

## Reproduction

All four directories already exist in the research workspace. Verify them
without rebuilding in place.

```bash
(
  set -e
  for stage in order60 assembly links order70; do
    python -B -m src.assembly.recovery "$stage" verify
  done
)
```

For fresh destinations, or to resume after a completed stage, use the
following sequence. Existing packages are verified and never overwritten.

```bash
(
  set -e
  for stage in order60 assembly links order70; do
    case "$stage" in
      order60) root=var/study2_step14/order60-extended/v1 ;;
      assembly) root=var/study2_step15/assembly-extended/v1 ;;
      links) root=var/study2_step15/source-links-extended/v1 ;;
      order70) root=var/study2_step15/source-navigation-extended/v1 ;;
    esac
    if [ ! -e "$root" ]; then
      python -B -m src.assembly.recovery "$stage" build
    fi
    python -B -m src.assembly.recovery "$stage" verify
  done
)
```

| Stage | Nodes | Edges | Manifest SHA-256 |
|---|---:|---:|---|
| order60 | 213,776 | 349,955 | `3ff63511e40ac2ab3352fe420818231d82abca5a94b6b7688e55cf90acdd93b6` |
| assembly | 213,776 | 349,955 | `a7bccf969503406af968a59f35e3337ed3843f81b4fc16dd985bc8903c1d6b82` |
| links | 213,776 | 350,492 | `46894b7f3b31dc07a5b64ef9d0d58c0727aa3935728b7868eccf6d8950864a91` |
| order70 | 213,834 | 350,700 | `09c4bb2517e80937930e38581e796bef771fc2e73a6ab34fee0919acf814d324` |

## Interpretation

Order 60 uses Order 55 v1, the R4.10 membership overlay and the complete
R4.12 relationship inventory. The 80 extensions retain their predecessor
records. The 79 new groups bring the active population to 1,736, including
29 protected approvals. One held group stays outside production. Canonical
IDs hash sorted member IDs. All unaffected canonical records and existing
label decisions are preserved. The 8,434 mapped representatives imply
6,698 logical reductions. All 216 directed relations have support, including
three reused triples. Historical evaluation judgments retain their scope.

Assembly rebuilds the support index from the extended native and derivation
ledgers. The 1,517 suppressed records include the weaker Paper 20 assertion.
The source policy adds 537 links, reuses 818 and suppresses 669 proposals.
One Hub Paper semantic hold remains. Documentary navigation supplies access
without asserting that link. Recomputing witnesses yielded 214,607 paths
including 150 bridges, 58 distinct spans, 208 evidence links and 86
authority-only bindings. All four families and 228 publication owners,
including 87-corrigendum, reconcile. No materialized records are unresolved.

For offline reads, use `with src.assembly.recovery.reader() as package`
and `package.lookup("nodes", identifier)` or `package.lookup("edges", identifier)`.
Use the reader in a dedicated process. It temporarily binds the historical
validators to the verified recovery parents and restores them on exit.
The final graph and index are `snapshot.json` and `provenance.sqlite3` under
the order70 directory. No database deployment, export or evaluation is included.
