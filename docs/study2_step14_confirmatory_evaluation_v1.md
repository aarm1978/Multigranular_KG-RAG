# Step 14 confirmatory evaluation protocol v1

Frozen before selection on 2026-11-28, against repository checkpoint `ff84cb35c19984d0dfea8a7263517ce5595a970b`. This prospective amendment supersedes the eight-member restriction, route stratification, illustrative precision calculations and 60/80/100 budgets of the historical [automatic acceptance blueprint](study2_step14_automatic_identity_acceptance_v0.1.md). All other scientific and historical authorities continue to apply.

## Population and judgments

The fixed sampling units are 1,629 complete automatic identity groups and 221 directed typed relation predictions in deduplicated-alignment/v1. All sizes are eligible. The 29 historical approvals are outside automatic evaluation. Each group contributes one judgment regardless of its member count. Each directed triple contributes one judgment regardless of its number of original witnesses. Scope is the actual group scope for identity and the original evidence scope for relations.

For identity, Supported requires evidence for the same scientific referent at compatible granularity across every representative. A clear material incompatibility permits an early Unsupported judgment. For a relation, assess the specific predicate and direction against the cited source-local evidence and ontology definition. Use Insufficient evidence when the available evidence cannot establish the hypothesis. An unanswered case remains missing. Reviewers see the hypothesis and original evidence through the refined v3 interface. Model decisions, routes, exposure, stratum and weights are private.

## Fixed selection

The frame manifest SHA-256 is `cda29232f06164b54939c4d5c51e3cf20bbd2c4c9beb3927ace5350aae77a533`. The workload-v1 case ledger SHA-256 is `1a62e6966c4b9825166b71936aaeb1eeb2ba4bef2835b50c465c0c673325241c`. The seed, generated once from system randomness before any draw, is `593625ccb6702e7c69e3490f57b612de58e9506bc0850cfa9f438f3b5d88d29d`. The frozen Python implementation in `src/annotation/alignment_review/confirmatory_design.py` specifies exact JSON serialization and separate random rank domains.

Within each approved size or predicate budget, start with occupied scope cells. Set the minimum to the smaller of two and the cell population. If their minima exceed the budget, merge the two smallest cells, breaking ties by sorted scope names, until feasible. Start at the minima and award each remaining place to the nonfull cell with the greatest proportional quota minus current allocation, breaking ties by scope name. The actual frame needs no mergers. Cells below show population / sample.

| Size or predicate | Within artifact | Across artifacts within family | Across families |
|---|---:|---:|---:|
| 2–8 | 992 / 72 | 326 / 24 | 119 / 9 |
| 9–24 | 67 / 7 | 64 / 7 | 32 / 4 |
| 25–50 | 2 / 2 | 8 / 2 | 12 / 4 |
| >50 | — | 1 / 1 | 6 / 3 |
| hasComponent | 107 / 48 | 26 / 12 | 1 / 1 |
| isVersionOf | 29 / 13 | 38 / 18 | 13 / 6 |
| isVariantOf | 7 / 7 | — | — |

Within each final cell, take the first n_h unique frame keys ranked by a domain-separated SHA-256 digest of the seed, cell and key. Under uniform pseudorandom ranks this implements independent simple random sampling without replacement. The inclusion probability is n_h/N_h and the weight is N_h/n_h, including 1 for censuses. Freeze the 240 keys once. Missing answers, exposure and workload never cause replacement.

## Reviewer assignment and calibration

Each reviewer gets 45 identities followed by 35 relations. Within each phase place sampled pilot-exposed keys first, eligible only for reviewers 2 and 3. Then place the others, processing each set in descending evidence-word count with seeded tie-breaking. Among reviewers with capacity, choose the smallest incremental sum of squared normalized loads. Features are words (coefficient 8), shown representatives, and one count per scope and relation predicate (coefficient 1). Each feature load is divided by the larger of 3 and its phase total. Break ties and order cases within each reviewer's phase by separate seeded ranks. Preserve exact frame keys and document achieved balance. Assignment does not change the probability design. Treat researcher involvement and reviewer-specific interpretation as potential measurement effects.

For common calibration, use one two-member identity and one directed relation outside both the selected sample and earlier pilot keys. Choose positive displayed word counts closest to 100 in each task, breaking ties by seeded rank. Rehearse full membership, granularity, direction, a material counterexample, and explicit insufficiency versus an unfinished case. Discuss the rubric together before independent review. Use a separate practice session. All three reviewers use the same exercise. Exclude its judgments from analysis. The 240 confirmatory assignments are disjoint. There is no formal inter-rater reliability estimand.

## Analysis and stopping

Analyze each population separately. For each of Supported, Unsupported, Insufficient evidence and Missing, define a binary indicator and report its count and weighted share, sum_h (N_h/N) x_h/n_h. Use the complete sampled denominator. Only Supported is a primary success. Report missingness by reviewer and cell. These are proportions of evaluation dispositions on the frozen prediction population. They do not estimate candidate recall or the latent correctness of unread cases.

Use the following design-adjusted score inversion for marginal two-sided 95% intervals and the primary one-sided 95% lower bound. First remove census strata from the uncertain portion. Let C be their observed category successes divided by N, R the total population in the remaining strata, w_h=N_h/R and q the weighted category share in that remaining portion. If R=0, report its exact census share as both bounds. Otherwise define

    D = max_h w_h (N_h - n_h) / [n_h (N_h - 1)].

Under independent finite-population sampling the exact design variance of q is the sum of w_h² (N_h−n_h) p_h(1−p_h) / [n_h(N_h−1)]. Replacing the coefficients by their maximum and using concavity bounds this variance by D p(1−p), where p is the true remaining share. Invert the score inequality (q−p)² ≤ z² D p(1−p). With a=z²D the roots are

    (q + a/2 ± sqrt(a q (1−q) + a²/4)) / (1+a).

Clip the roots to [0,1] and transform each endpoint by C+(R/N) times the root. Use the standard normal 0.975 quantile for two-sided intervals and the 0.95 quantile for the one-sided lower bound. An error-free noncensus sample retains uncertainty. Census strata carry zero sampling variance. The variance envelope permits unequal stratum rates and can widen intervals under disproportionate allocation. Normal score calibration is approximate for discrete counts and small strata. The bounds are marginal, without simultaneous coverage guarantees, and omit reviewer measurement error.

Use unrounded values. For each population separately, both weighted Supported ≥0.90 and its one-sided 95% lower bound ≥0.80 must hold. Report a failed criterion and hold the corresponding automatic production authorization for a separate researcher decision. Complete one evaluation and stop. No automatic correction, replacement, new round or threshold revision follows. A passing result records performance against the gate and makes no graph write.
