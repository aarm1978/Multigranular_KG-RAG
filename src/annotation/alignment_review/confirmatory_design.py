"""Frozen probability design, reviewer allocation and finite-population score analysis."""
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
import math
from statistics import NormalDist

SEED = "593625ccb6702e7c69e3490f57b612de58e9506bc0850cfa9f438f3b5d88d29d"
BUDGET = {
    "2-8": 105,
    "9-24": 18,
    "25-50": 8,
    ">50": 4,
    "hasComponent": 61,
    "isVersionOf": 37,
    "isVariantOf": 7,
}
CATEGORIES = ("Supported", "Unsupported", "Insufficient evidence", "Missing")


def key(row):
    """Serialize an exact group or directed triple key, preserving direction."""
    return json.dumps(row["frameKey"], separators=(",", ":"), ensure_ascii=True)


def rank(domain, *identity):
    """Domain-separated pseudorandom rank from the single prospective seed."""
    raw = json.dumps(
        [SEED, domain, *identity], separators=(",", ":"), ensure_ascii=True
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def band(row):
    """Select the approved size or predicate allocation."""
    size = row["groupSize"]
    if size is None:
        return row["predicate"]
    if size < 2:
        raise ValueError("Invalid identity group size")
    return next(
        label
        for limit, label in ((8, "2-8"), (24, "9-24"), (50, "25-50"), (math.inf, ">50"))
        if size <= limit
    )


def scope_cells(scopes, budget):
    """Coarsen only if necessary, then round under integer lower and upper bounds."""
    cells = {tuple([s]): n for s, n in scopes.items() if n}
    total = sum(cells.values())
    if not 0 < budget <= total:
        raise ValueError("Infeasible stratum budget")
    while sum(min(2, n) for n in cells.values()) > budget:
        a, b = sorted(cells, key=lambda s: (cells[s], s))[:2]
        cells[tuple(sorted(a + b))] = cells.pop(a) + cells.pop(b)
    counts = {c: min(2, n) for c, n in cells.items()}
    while sum(counts.values()) < budget:
        chosen = min(
            (c for c in cells if counts[c] < cells[c]),
            key=lambda c: (total * counts[c] - budget * cells[c], c),
        )
        counts[chosen] += 1
    return [(c, cells[c], counts[c]) for c in sorted(cells)]


def draw(rows):
    """Sample once within the preallocated cells using seeded uniform hash ranks."""
    buckets = defaultdict(list)
    for row in rows:
        buckets[band(row)].append(row)
    if set(buckets) != set(BUDGET) or len({key(r) for r in rows}) != len(rows):
        raise ValueError("Frame coverage drift")
    sample, strata = [], {}
    for block, budget in BUDGET.items():
        pop = buckets[block]
        for scopes, N, n in scope_cells(Counter(r["scope"] for r in pop), budget):
            h = block + "/" + "+".join(scopes)
            strata[h] = dict(
                phase=pop[0]["phase"],
                scopes=scopes,
                population=N,
                sample=n,
                inclusionProbability=n / N,
                designWeight=N / n,
            )
            pool = [r for r in pop if r["scope"] in scopes]
            pool.sort(key=lambda r: (rank("sample", h, key(r)), key(r)))
            sample.extend(dict(r, stratum=h) for r in pool[:n])
    return sample, strata


def allocate(sample, exposed):
    """Balance loads within each phase while reserving exposed cases for reviewers 2 and 3."""
    result = {i: [] for i in (1, 2, 3)}
    for phase, cap in (("Identity", 45), ("Typed relation", 35)):
        pool = [r for r in sample if r["phase"] == phase]
        if len(pool) != 3 * cap:
            raise ValueError("Reviewer quota drift")
        loads = {i: Counter() for i in result}

        def features(r):
            """Primary displayed words, member/witness count and scientific composition."""
            f = {
                "words": r["evidenceWords"],
                "members": r["representatives"],
                r["scope"]: 1,
            }
            if r["predicate"]:
                f[r["predicate"]] = 1
            return f

        totals = Counter()
        for r in pool:
            totals.update(features(r))
        counts = Counter()
        for r in sorted(
            pool,
            key=lambda r: (
                key(r) not in exposed,
                -r["evidenceWords"],
                rank("order", key(r)),
            ),
        ):
            f = features(r)

            def cost(i):
                """Incremental normalized squared-load objective using exact arithmetic."""
                return sum(
                    Fraction(
                        (8 if k == "words" else 1) * (2 * loads[i][k] * v + v * v),
                        max(3, totals[k]) ** 2,
                    )
                    for k, v in f.items()
                )

            eligible = [
                i
                for i in result
                if counts[i] < cap and (i != 1 or key(r) not in exposed)
            ]
            who = min(eligible, key=lambda i: (cost(i), rank("tie", key(r), i)))
            result[who].append(r)
            loads[who].update(f)
            counts[who] += 1
    for i in result:
        result[i].sort(key=lambda r: (r["phase"], rank("presentation", i, key(r))))
    return result


def calibration(rows, selected, exposed):
    """Choose a short complete example of each task from outside both samples and pilots."""
    available = [
        r for r in rows if key(r) not in selected | exposed and r["evidenceWords"] > 0
    ]
    return [
        min(
            (
                r
                for r in available
                if r["phase"] == phase and (phase != "Identity" or r["groupSize"] == 2)
            ),
            key=lambda r: (abs(r["evidenceWords"] - 100), rank("calibration", key(r))),
        )
        for phase in ("Identity", "Typed relation")
    ]


def score(cells, z):
    """Bounded score inversion with known census contribution and stratified FPC variance envelope."""
    if any(not (0 < n <= N and 0 <= successes <= n) for N, n, successes in cells):
        raise ValueError("Invalid stratum result")
    total = sum(N for N, _, _ in cells)
    exact = sum(x for N, n, x in cells if n == N) / total
    rest = [(N, n, x) for N, n, x in cells if n < N]
    R = sum(N for N, _, _ in rest)
    if not R:
        return exact, exact, exact
    q = float(sum(Fraction(N * x, R * n) for N, n, x in rest))
    D = max((N / R) * (N - n) / (n * (N - 1)) for N, n, _ in rest)
    a = z * z * D
    center = (q + a / 2) / (1 + a)
    radius = math.sqrt(a * q * max(0, 1 - q) + a * a / 4) / (1 + a)
    weight = R / total
    return (
        float(sum(Fraction(N * x, total * n) for N, n, x in cells)),
        exact + weight * max(0, center - radius),
        exact + weight * min(1, center + radius),
    )


def analyze(strata, observations):
    """Compute separate design-weighted category estimates and the frozen two-part gate."""
    out = {}
    if set(strata) != set(observations):
        raise ValueError("Missing analysis stratum")
    for phase in ("Identity", "Typed relation"):
        summary = {}
        for category in CATEGORIES:
            cells = []
            for h, s in strata.items():
                if s["phase"] != phase:
                    continue
                answers = observations[h]
                if len(answers) != s["sample"] or any(
                    a not in CATEGORIES for a in answers
                ):
                    raise ValueError("Invalid stratum observations")
                cells.append((s["population"], s["sample"], answers.count(category)))
            p, lo, hi = score(cells, NormalDist().inv_cdf(0.975))
            summary[category] = dict(
                sampleCount=sum(x for _, _, x in cells),
                proportion=p,
                interval95=[lo, hi],
            )
            if category == "Supported":
                lower = score(cells, NormalDist().inv_cdf(0.95))[1]
                summary["oneSidedLower95"] = lower
                summary["meetsCriteria"] = p >= 0.90 and lower >= 0.80
        out[phase] = summary
    return out
