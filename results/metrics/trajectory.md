# Structural Metrics Trajectory

This report implements the cumulative internal trajectory from `docs/evaluation_decisions.md`. Both variants are always reported. The full graph is the primary description of the actual KG product; the filtered view is a sensitivity analysis and does not alter graph content.

## Order 70 consolidation

**The full KG retained 195,522 logical referents (CR 0.968468). The eight embedding-discovery classes retained 5,760 (pooled CR 0.475994).** Assembly preserved the consolidation achieved at Order 60 in every baseline class. Each unmapped representative and each materialized canonical group counts once against the fixed Order 55 population.

| Scope | Order 55 representatives | Order 60 logical referents | Order 70 logical referents | Order 60 CR | Order 70 CR | Reduction from Order 55 |
|---|---:|---:|---:|---:|---:|---:|
| Full KG | 201,888 | 195,522 | 195,522 | 0.968468 | 0.968468 | 6,366 (3.15%) |
| Eight embedding-discovery classes pooled | 12,101 | 5,760 | 5,760 | 0.475994 | 0.475994 | 6,341 (52.40%) |

The eight classes comprise **5.99%** of the Order 55 population and account for **99.61%** of the reduction in logical referents. The remaining 25 reductions occurred in DatasetResource (11), Paper (7) and Repository (7). Within the eight classes, reductions ranged from 4.07% for Workflow to 59.93% for ProcessBasedModel. See the [class breakdown](#consolidation-within-the-embedding-discovery-classes).

The [discovery scope](../../docs/study2_step14_embedding_preflight.md) was defined prospectively. The pooled CR is a retrospective descriptive analysis. It divides summed logical counts by summed baseline counts and includes every representative in scope, even those left unconsolidated, regardless of discovery or acceptance route. Neither CR estimates identity accuracy or isolates the effect of embeddings.

**File-inventory-excluded sensitivity.** At both Orders 60 and 70, 189,187 baseline representatives yielded 182,821 logical referents, a reduction of 6,366 (3.36%) and CR of 0.966351. This view tests the effect of excluding file inventories across the graph.

## Table A — Full KG

Primary description of the complete KG at each construction point.

| Construction point | Nodes | Edges | Information density | Informative attributes per node | Incident edges per node | Relational richness | Consolidation ratio |
|---|---:|---:|---:|---:|---:|---:|---|
| HydroShare (det.) [HS v0.1.6] | 1303 | 1628 | 3.774367 | 1.275518 | 2.498849 | 1.342287 | 1.000000 (mention level pre consolidation) |
| + GitHub (det.) [HS v0.1.6; refs v1] | 14083 | 14393 | 3.953135 | 1.909110 | 2.044025 | 1.051765 | 1.000000 (mention level pre consolidation) |
| + Hub (det.) [HS v0.1.6; refs v1] | 18750 | 21037 | 5.564747 | 3.320800 | 2.243947 | 1.159680 | 1.000000 (mention level pre consolidation) |
| + Publications (det.) [HS v0.1.6; refs v1] | 28406 | 32809 | 5.513518 | 3.203513 | 2.310005 | 1.138210 | 1.000000 (mention level pre consolidation) |
| + Accepted semantics and approved derivations (pre-alignment) | 215653 | 337562 | 4.471021 | 1.340417 | 3.130603 | 1.617979 | 1.000000 (mention level pre consolidation) |
| step14 exact deduplicated | 201888 | 323515 | 4.568523 | 1.363627 | 3.204896 | 1.654269 | 1.000000 (mention level pre consolidation) |
| step14 materialized | 203545 | 331745 | 4.612199 | 1.352526 | 3.259672 | 1.689597 | 0.968468 (mapped representatives counted once per canonical group) |
| Final assembled KG | 203603 | 332490 | 4.618773 | 1.352711 | 3.266062 | 1.693369 | 0.968468 (mapped representatives counted once per canonical group) |

## Table B — File-inventory-excluded sensitivity analysis

Sensitivity analysis only. File-inventory entities remain legitimate content in the actual KG and are not deleted from graph outputs.

| Construction point | Nodes | Edges | Information density | Informative attributes per node | Incident edges per node | Relational richness | Consolidation ratio |
|---|---:|---:|---:|---:|---:|---:|---|
| HydroShare (det.) [HS v0.1.6] | 546 | 871 | 4.849817 | 1.659341 | 3.190476 | 1.747253 | 1.000000 (mention level pre consolidation) |
| + GitHub (det.) [HS v0.1.6; refs v1] | 1624 | 1934 | 4.219828 | 1.838054 | 2.381773 | 1.394089 | 1.000000 (mention level pre consolidation) |
| + Hub (det.) [HS v0.1.6; refs v1] | 6049 | 8094 | 8.694660 | 6.018515 | 2.676145 | 1.400066 | 1.000000 (mention level pre consolidation) |
| + Publications (det.) [HS v0.1.6; refs v1] | 15705 | 19866 | 6.677619 | 4.147724 | 2.529895 | 1.213435 | 1.000000 (mention level pre consolidation) |
| + Accepted semantics and approved derivations (pre-alignment) | 202952 | 324619 | 4.495861 | 1.296888 | 3.198973 | 1.653825 | 1.000000 (mention level pre consolidation) |
| step14 exact deduplicated | 189187 | 310572 | 4.601717 | 1.318489 | 3.283228 | 1.695159 | 1.000000 (mention level pre consolidation) |
| step14 materialized | 190844 | 318802 | 4.648011 | 1.307041 | 3.340970 | 1.732483 | 0.966351 (mapped representatives counted once per canonical group) |
| Final assembled KG | 190902 | 319547 | 4.655011 | 1.307252 | 3.347760 | 1.736493 | 0.966351 (mapped representatives counted once per canonical group) |

## Table C — Sensitivity effect

Every delta is `file_inventory_excluded − full`. Parenthesized values are percentage deltas relative to the full value; `—` indicates a zero denominator.

| Construction point | Excluded nodes | Excluded edges | Excluded nodes as percentage of full graph | Delta information density | Delta informative attributes per node | Delta incident edges per node | Delta relational richness | Delta consolidation ratio |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| HydroShare (det.) [HS v0.1.6] | 757 | 757 | 58.096700% | +1.075450 (+28.494%) | +0.383823 (+30.092%) | +0.691627 (+27.678%) | +0.404966 (+30.170%) | +0.000000 (+0.000%) |
| + GitHub (det.) [HS v0.1.6; refs v1] | 12459 | 12459 | 88.468366% | +0.266693 (+6.746%) | -0.071056 (-3.722%) | +0.337748 (+16.524%) | +0.342324 (+32.548%) | +0.000000 (+0.000%) |
| + Hub (det.) [HS v0.1.6; refs v1] | 12701 | 12943 | 67.738667% | +3.129913 (+56.245%) | +2.697715 (+81.237%) | +0.432198 (+19.261%) | +0.240386 (+20.729%) | +0.000000 (+0.000%) |
| + Publications (det.) [HS v0.1.6; refs v1] | 12701 | 12943 | 44.712385% | +1.164101 (+21.114%) | +0.944211 (+29.474%) | +0.219890 (+9.519%) | +0.075225 (+6.609%) | +0.000000 (+0.000%) |
| + Accepted semantics and approved derivations (pre-alignment) | 12701 | 12943 | 5.889554% | +0.024840 (+0.556%) | -0.043529 (-3.247%) | +0.068370 (+2.184%) | +0.035846 (+2.215%) | +0.000000 (+0.000%) |
| step14 exact deduplicated | 12701 | 12943 | 6.291112% | +0.033194 (+0.727%) | -0.045138 (-3.310%) | +0.078332 (+2.444%) | +0.040890 (+2.472%) | +0.000000 (+0.000%) |
| step14 materialized | 12701 | 12943 | 6.239898% | +0.035812 (+0.776%) | -0.045485 (-3.363%) | +0.081298 (+2.494%) | +0.042886 (+2.538%) | -0.002117 (-0.219%) |
| Final assembled KG | 12701 | 12943 | 6.238120% | +0.036238 (+0.785%) | -0.045459 (-3.361%) | +0.081698 (+2.501%) | +0.043124 (+2.547%) | -0.002117 (-0.219%) |

## Counting Policy

Each nonempty informative attribute key counts once. Incoming and outgoing edge instances contribute to information density; distinct incident relation names contribute to relational richness. A self-loop counts once for its node.

**Administrative/identifier exclusion set:** `archiveFormat`, `bagUrl`, `canonicalName`, `checksum`, `contentAvailable`, `contributions`, `contributorType`, `createdAt`, `curationStatus`, `declaredLicenseMetadata`, `doi`, `downloadUrl`, `downloaded`, `downloadedFileCount`, `edgeId`, `email`, `extractionMethod`, `fileName`, `filePath`, `fileTotalCount`, `fullName`, `fundingAgencyUrl`, `githubId`, `githubStats`, `homepage`, `host`, `htmlUrl`, `hydroshareResourceId`, `hydroshareUserId`, `id`, `identifier`, `identifierRegime`, `identifierType`, `identifierValue`, `identifiers`, `identityRegime`, `internalId`, `inventoryId`, `launchURL`, `login`, `manifestType`, `mentionCount`, `metricExclusion`, `modifiedAt`, `moduleRoleId`, `nodeId`, `normalizedValue`, `orcid`, `originalValue`, `paperId`, `path`, `phaseAField`, `phaseAVersion`, `profileUrl`, `pushedAt`, `rawSource`, `repoId`, `requestUrlBase`, `requestUrlBaseFile`, `resourceId`, `ror`, `selectionReason`, `selectionReasonHistogram`, `sizeBytes`, `sourceArtifact`, `sourceDeclarations`, `sourceLocation`, `sourcePath`, `sourceRepoId`, `sourceType`, `spdxId`, `timestamp`, `toolIconUrl`, `toolId`, `updatedAt`, `url`, `urls`

**Class-specific administrative exclusions:** ExecutionEnvironment: `pinnedCount`, `pinnedSetEvidence`, `prefix`; Identifier: `idType`, `value`; License: `declarationKind`, `declarationScope`, `key`; Repository: `forkParent`, `owner`; Tool: `cffVersion`, `declaredLicenseKind`, `declaredLicenseSourceValue`, `repository`, `repositoryCode`

**File-inventory classes:** `DatasetFile` (A-D03), `File` (A-C02), and `RepoFile` (A-C02). Excluded edges are derived only from incident excluded endpoints; relation names and node degrees are not selectors.

**External URL stub note:** Because url and host are excluded as identifier/administrative fields, external-URL stub nodes may have near-zero informative-attribute density. This is intentional and honest: unresolved stubs are information-poor, while their incident relations still contribute to structural density.

## Order-50 frozen-scope interpretation

Order 50 is the evaluation-only, occurrence-level pre-alignment checkpoint, not the final assembled KG. It includes approved post-acceptance relationships and retains 472 isolated nodes. Historical deterministic rows remain unchanged. See [the promotion and scope record](../../docs/study2_order50_frozen_scope_checkpoint.md) for authority hashes, residual limitations and the separate Step 15 source-provenance requirement. No new measurement was performed during promotion.

## Orders 55 and 60

Order 55 measures the frozen exact-deduplicated source-local graph. Order 60 retains those physical nodes and adds canonical nodes and alignment edges. Its logical numerator counts each unmapped representative and each materialized group once. The denominator remains the Order 55 mention population for the corresponding view.

## Consolidation within the embedding-discovery classes

The full-graph counts below include every unconsolidated representative. Each row has an Order 55 CR of 1.000000. Order 60 CR divides the remaining logical entities by the same row’s Order 55 count. The combined row pools counts across classes. [Saved consolidation results](snapshots/step14_materialized.json)

| Scope | Order 55 logical entities | Order 60 logical entities | Order 60 CR | Reduction (entities) | Reduction (%) |
|---|---:|---:|---:|---:|---:|
| Global | 201,888 | 195,522 | 0.968468 | 6,366 | 3.15% |
| Tool | 5,766 | 2,488 | 0.431495 | 3,278 | 56.85% |
| Algorithm | 1,257 | 752 | 0.598250 | 505 | 40.18% |
| Workflow | 123 | 118 | 0.959350 | 5 | 4.07% |
| AgentBasedModel | 16 | 12 | 0.750000 | 4 | 25.00% |
| ConceptualModel | 132 | 78 | 0.590909 | 54 | 40.91% |
| MLModel | 2,163 | 1,200 | 0.554785 | 963 | 44.52% |
| ProcessBasedModel | 2,401 | 962 | 0.400666 | 1,439 | 59.93% |
| StatisticalModel | 243 | 150 | 0.617284 | 93 | 38.27% |
| Eight classes combined | 12,101 | 5,760 | 0.475994 | 6,341 | 52.40% |

## Order 70 assembly contribution and provenance

The [accepted assembly](../../docs/study2_step15_assembly.md) added 58 EvidenceSpan nodes and 745 edges to Order 60, comprising 537 source links and 208 hasEvidence edges. Both physical views include these additions. The spans and hasEvidence edges provide documentary access. EvidenceSpan has no Order 55 population, so its comparable CR is null. The 86 authority-only bindings remain separate. The Hub Paper retains its bibliographic hold `NO_PUBLICATION_LINK_DOI_OR_CITATION` despite its documentary bridge.

The researcher ran and reviewed Order 70 on 2026-12-15 at commit `1b9f91817f429d2b4679edd27e7cfb3830b16119` (exit 0). Promotion preserved the [metric JSON](snapshots/step16_final_assembled.json) byte-for-byte. The runtime summary remains local.

| Artifact | SHA-256 |
|---|---|
| Source-navigation v1 manifest | `51a8e054c7d8acc62c833fb7269772badacd00c0a9102731add7dd3b4630dbe3` |
| Assembly snapshot | `f246e3a5ff8cf0652b8e70ac09210da9ba1bf58181f58b9513d1ffd0b934704b` |
| Order 70 metric JSON | `4000cf722bf187057cc723fc3f3d8c68b789268217f5e96412a702d24dbff081` |
| Local runtime summary | `aac17c2e451c123f2f1098a4541beac3b45fa934e9d99e129be07b36660919cb` |
| Local trajectory preview | `847342687537916dcc1b2fc98b3272ea2f5198467975dc77d822bf55c396c5b3` |
