# Step 14 alignment review instrument

The researcher pilot tests usability and workload. Its judgments stay outside alignment decisions and confirmatory evaluation. The instrument uses the verified `deduplicated-alignment/v1` automatic frames. They contain 1,629 identity groups with 7,966 retained source-local representatives, and 221 directed relations. The 29 historical approvals are excluded from automatic identity evaluation. The completed seven-case pilot remains in `researcher-pilot-v2/`, together with its original application, judgments and timing. Use the v2 bundled application for historical exports. The refined instrument is packaged separately under `researcher-pilot-v3/` with the same private frame keys and a fresh session.

## Confirmatory release

The [prospective protocol](study2_step14_confirmatory_evaluation_v1.md) governs the single 240-case draw from the revised frames. The case lists, exposure flags, design weights, mappings, ZIPs and returned exports are local research artifacts. Distribute only the appropriate `Reviewer-1.zip`, `Reviewer-2.zip` or `Reviewer-3.zip` from `var/study2_step14/alignment-evaluation/confirmatory-v1/`. Reviewer 1 is reserved for the researcher exposed to the pilot. Each archive contains its own English launch and export instructions and a separate copy of the common two-case calibration exercise.

Run the custodian verification from the repository root:

~~~bash
python -m src.annotation.alignment_review.confirmatory verify
~~~

This rebuilds in a temporary directory and compares all ZIPs, crosswalks, the weighted assignment ledger and workload totals byte-for-byte. To reconstruct a lost release in a fresh ignored directory, run the same module with `build`. Keep the frozen inputs, seed and design fixed.

After the one evaluation closes, store the three returned confirmatory exports under distinct filenames. For example, from the repository root:

~~~bash
D=var/study2_step14/alignment-evaluation/confirmatory-v1
python -m src.annotation.alignment_review.confirmatory analyze --exports \
  "$D/returns/Reviewer-1.json" "$D/returns/Reviewer-2.json" "$D/returns/Reviewer-3.json"
~~~

The analyzer joins each export to its reviewer, package digest and complete alias list. If a reviewer returns no export by closure, pass the available exports. All their unreturned assignments count as missing. Partial sessions retain explicit insufficient-evidence answers separately from unanswered cases. Interpret each population’s `meetsCriteria` under the frozen stopping and authorization rule.

## Run the portable pilot

From the repository root, use the prepared local package:

```bash
P=var/study2_step14/alignment-evaluation/researcher-pilot-v3
python "$P/reviewer/app.py" serve --port 8794
```

Open `http://127.0.0.1:8794` and choose **Start review**. **Pause** saves the current case. After stopping the server, the same command and **Resume review** restore the cursor, judgments and comments. **Previous** permits corrections. **Save & Next** also works for unanswered cases. On the last case, **Save & finish** saves and pauses even if some cases remain unanswered.

**Export results** downloads a JSON snapshot. To export from the terminal, including after closing the server:

```bash
P=var/study2_step14/alignment-evaluation/researcher-pilot-v3
python "$P/reviewer/app.py" export --output "$P/pilot-results.json"
```

Choose a fresh export filename for each snapshot. The export contains every neutral case alias, current judgment, optional comment and problematic occurrences, correction history, cursor, session transitions, per-case visits and revisits, elapsed, foreground and interaction-based active seconds, and totals. The custodian joins the export to the private crosswalk by package digest and case alias.

## Data preparation and distribution

To reproduce the package under a fresh ignored directory, run:

```bash
python -m src.annotation.alignment_review.projected \
  --evaluator researcher \
  --output var/study2_step14/alignment-evaluation/researcher-pilot-v3-replay
```

Distribute only a fresh `reviewer/` folder. It runs with standard-library Python 3.9+ independently of the repository or corpus. Use a separate package and evaluator identifier for each person. Keep `private/mapping.json`, the SQLite session and exported judgments local. To prepare a different explicitly selected exploratory set, pass `--selection FILE` with private JSON arrays `identity` (frame group keys) and `relations` (ordered subject, predicate, object keys). The preparer never draws a probability sample.

The default resolves each v1 private case key against the revised dispositions. It reuses C02–C06. The original C01 became a singleton. Its replacement preserves the within-artifact, two-member task. C07 exercises a changed directed relation whose two original citation witnesses both differ from their retained representatives. Pilot timings and judgments have no population-level interpretation.

The following counts describe the completed v2 pilot.

| Case | Hypothesis | Original extraction members → representatives | Original excerpt references → distinct excerpts | Original surrounding windows → distinct windows |
|---|---|---:|---:|---:|
| C01 | Within-artifact identity, replacement | 4 → 2 | 4 → 2 | 4 → 2 |
| C02 | CuPy, same-family cross-artifact | 5 → 5 | 5 → 5 | 5 → 5 |
| C03 | NextGen framework, cross-family | 150 → 122 | 180 → 131 | 167 → 118 |
| C04 | hasComponent | 2 → 2 | 2 → 2 | 2 → 2 |
| C05 | isVariantOf | 2 → 2 | 2 → 2 | 2 → 2 |
| C06 | isVersionOf | 2 → 2 | 5 → 5 | 5 → 5 |
| C07 | hasComponent, reprojected endpoints | 2 → 2 | 2 → 1 | 2 → 1 |

Relation member counts describe displayed witnesses. In C07 the subject and object each have an original citation at the same excerpt. Both directional bindings remain available.

## Evidence and review behavior

The public view presents each retained representative once. The private crosswalk joins each representative and each displayed evidence row to its original extraction records, evidence pointers, hashes and frame membership or directed citation bundle. The preparer checks both sides of each original citation bundle through the duplicate mapping and current membership ledger. Original witness records supply the quotations even when their retained representatives have different source-record IDs.

Exact surrounding windows are indexed across the whole case. Within each artifact a window has one expandable display. Each reuse links to that artifact’s display and highlights the selected original span inline. Individual source locations and offsets remain attached to each mention. Cases with different document coordinates or different surrounding text preserve those differences.

Case, artifact, occurrence and quote aliases apply locally. The identity heading uses a frequent member label. Every member keeps its own original labels, class, available version and granularity, artifact and evidence references. One exact source text has one displayed quote per artifact in each case. Repeated references link back to that quote and keep their own locations. Distinct text, including differences in whitespace, stays separate. Optional surrounding text uses exact offsets in hash-matched publication units or Hub source text. GitHub and HydroShare text comes from original request source units with matching owner, revision, digest and literal offsets. A deterministic GitHub blob citation can also resolve to a unique literal in its pinned file at the named commit. The private binding records the source and coordinates. A primary quotation with unavailable surrounding text is labeled separately from missing evidence. Original artifact links and recorded file, section or line locations provide further context where available. Missing spans are visible.

Directed relation cases retain the frozen subject and object witness sets, applicable ontology v0.1.9 signature, original full excerpts and the exact cited slices. Case preparation checks the source-record hash, evidence-record hash, full-quote hash and offsets. Reviewers judge the predicate and direction. They see the relevant witnesses without having to assess the full endpoint groups. Model reasoning, confidence, previous decisions, routes and private identifiers are outside the reviewer data.

A reviewer can record a counterexample immediately. For identity **Supported**, reaching the end of the evidence enables a single whole-group attestation. Scrolling measures presentation only. The reviewer decides whether every member supports the hypothesis. Each single-choice change and optional comment autosaves. A case-bound browser draft protects the short debounce interval; the SQLite record survives restarts. Use one active tab per package. Revision checks prevent stale tabs from overwriting newer commits.

## Prospective timing

Five-second heartbeats and saved actions persist three per-case counters, also totaled in the export.

- `elapsedSeconds` measures wall time between received events in an open, unpaused visit, including background time.
- `foregroundSeconds` measures browser-visible, focused time, including quiet reading after the last interaction.
- `activeSeconds` measures the portion of foreground time within 60 seconds of keyboard, pointer or scroll activity.

Pause ends accrual. Reopening after interruption starts a fresh interval at the last saved cursor. The unobserved tail before interruption is unavailable. Browser focus, background throttling and device suspension limit these proxies for cognitive review time. The historical v2 export uses its original heartbeat-gap rule and has no foreground measurement.

## Unsampled workload inventory

The ignored `alignment-evaluation/workload-v1/cases.jsonl` contains one private measurement per automatic frame key. `summary.json` records totals, medians, nearest-rank 90th percentiles and maxima by phase, alignment scope, identity size band, size band within scope and relation predicate. To reproduce it at a fresh location:

~~~bash
python -m src.annotation.alignment_review.projected --inventory \
  --output var/study2_step14/alignment-evaluation/workload-replay
~~~

A display is an exact primary excerpt or cited slice displayed once per case and source artifact. Word counts split the displayed literals on whitespace. Optional windows are counted separately, including the highlighted excerpt. Summing both word counts would count the highlighted text twice. Identity size counts retained representatives. Relation records carry both endpoint group sizes and the number of representatives shown as witnesses. Relation scope describes the cited evidence.

| Identity group size | Cases | Median evidence words | 90th percentile |
|---|---:|---:|---:|
| 2 | 772 | 65 | 144 |
| 3–5 | 520 | 132 | 284 |
| 6–10 | 204 | 285 | 578 |
| 11–50 | 126 | 605 | 1,130 |
| 51+ | 7 | 2,120 | 11,147 |

| Alignment scope | Identity cases | Median identity words | Relation cases | Median relation words |
|---|---:|---:|---:|---:|
| Within artifact | 1,061 | 106 | 143 | 60 |
| Across artifacts within family | 399 | 127 | 64 | 115 |
| Across families | 169 | 126 | 14 | 149 |
