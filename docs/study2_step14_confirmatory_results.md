# Step 14 confirmatory evaluation closure

The frozen analyzer joined all three independent exports for each snapshot to their original reviewer assignments. Reviewer 1 supplied the same confirmatory return in both analyses. The separate calibration export contributed zero cases. The following estimates use all 135 identity groups or all 105 directed relations with their frozen weights and finite-population score intervals.

| Export set | Population | Supported / Unsupported / Insufficient / Missing (counts) | Weighted Supported (95% interval) | One-sided lower 95% | Gate |
|---|---|---|---:|---:|---|
| Initial | Identity | 129 / 2 / 1 / 3 | 96.55% (91.77%–98.59%) | 92.77% | Pass |
| Initial | Typed relation | 91 / 11 / 3 / 0 | 86.68% (80.90%–90.86%) | 81.94% | Fail |
| Revised | Identity | 134 / 0 / 1 / 0 | 99.75% (96.61%–99.98%) | 97.46% | Pass |
| Revised | Typed relation | 104 / 1 / 0 / 0 | 99.55% (97.38%–99.55%) | 98.01% | Pass |

The original relation result cleared the 0.80 lower-bound threshold and missed the 0.90 point-estimate threshold. The original identity analysis included three unanswered cases. Revisions followed clarifications distinguishing semantic alignment from entity labeling and collective evidential support from a requirement that each span independently establish the entire hypothesis. Reviewers received clarifications at different times. The researcher used AI-assisted consultations. The revised estimates describe reconsideration of the same sampled cases. They preserve the initial results as the record of the original evaluation. Production authorization, including disposition of the initial relation hold, requires a separate researcher decision.

The private closure archive under `var/study2_step14/alignment-evaluation/confirmatory-results/v1/` contains `initial.json` and `revised.json` with every category estimate and interval. Original returns remain under `inputs/`.

The bounded preparatory screen compares every pair of endpoint member-label sets across 221 directed triples. It retains original spelling and flags literal equality, case/punctuation/spacing variants, terminal model/framework/software/tool descriptors and short explicit parenthetical forms. These surface cues can overflag shared aliases and miss synonyms. Of 44 flagged triples, 33 share an exact member label, including 18 with identical displayed endpoint labels. Including all initial or revised adverse judgments, all nonblank comments/problematic-occurrence fields, and the three specifically requested cases yields 49 primary triples and five identity cases. The package supplies 74 focal referents, 60 additional incident triples for context, and original source evidence for 766 occurrences. A suggested label edit, membership change, directed relation change and local extraction concern each require a distinct disposition. No quality judgments have been generated or applied.

Run `python -m src.annotation.alignment_review.closure` from the repository root to reproduce the two analyses and verify the ignored `quality-review-v1/` package against its archived contents.
