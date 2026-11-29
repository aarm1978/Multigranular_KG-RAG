"""Design, missingness and separation checks for the frozen one-time evaluation."""
from collections import Counter
from math import isclose
import json

import pytest

from src.annotation.alignment_review import confirmatory as release
from src.annotation.alignment_review import confirmatory_design as design


def test_scope_minima_coarsening_and_census():
    assert design.scope_cells({"a": 1, "b": 1, "c": 12}, 4) == [
        (("a",), 1, 1),
        (("b",), 1, 1),
        (("c",), 12, 2),
    ]
    assert design.scope_cells({"a": 3, "b": 4, "c": 20}, 4) == [
        (("a", "b"), 7, 2),
        (("c",), 20, 2),
    ]
    for scopes, N, n in design.scope_cells({"a": 119, "b": 992, "c": 326}, 105):
        assert n == {"a": 9, "b": 72, "c": 24}[scopes[0]]


def test_draw_assignment_and_calibration_replay_on_synthetic_frame():
    rows = []
    for b, cap in design.BUDGET.items():
        size = {"2-8": 2, "9-24": 12, "25-50": 27, ">50": 55}.get(b)
        for i in range(cap + 5):
            rows.append(
                dict(
                    frameKey=f"{b}-{i}",
                    phase="Identity" if size else "Typed relation",
                    groupSize=size,
                    representatives=size or 2,
                    scope=f"scope{i%3}",
                    evidenceWords=i + 8,
                    predicate=None if size else b,
                )
            )
    sample, strata = design.draw(rows)
    assert (sample, strata) == design.draw(rows[::-1])
    assert Counter(design.band(r) for r in sample) == design.BUDGET
    assert all(
        s["sample"] >= 2 or s["sample"] == s["population"] for s in strata.values()
    )
    for s in strata.values():
        assert isclose(s["designWeight"] * s["inclusionProbability"], 1)
    exposed = {design.key(r) for r in sample[::21]}
    selected = {design.key(r) for r in sample}
    a = design.allocate(sample, exposed)
    assert a == design.allocate(sample[::-1], exposed)
    assert not exposed.intersection(design.key(r) for r in a[1])
    assert (
        len(selected) == 240
        and {design.key(r) for rr in a.values() for r in rr} == selected
    )
    for rr in a.values():
        assert Counter(r["phase"] for r in rr) == {"Identity": 45, "Typed relation": 35}
    practice = design.calibration(rows, selected, exposed)
    assert len(practice) == 2 and not selected.intersection(
        design.key(r) for r in practice
    )


def test_stratified_score_endpoints_and_unequal_weights():
    assert design.score([(7, 7, 4)], 1.96) == (4 / 7, 4 / 7, 4 / 7)
    p, lo, hi = design.score([(100, 10, 10), (60, 60, 60)], 1.96)
    assert p == 1 and hi == pytest.approx(1)
    assert lo == pytest.approx((60 + 100 / (1 + 1.96**2 * 90 / (10 * 99))) / 160)
    p, lo, hi = design.score([(100, 10, 0), (60, 30, 0)], 1.96)
    assert p == 0 and lo == pytest.approx(0) and 0 < hi < 1
    p, lo, hi = design.score([(600, 60, 30), (40, 20, 18), (7, 7, 0)], 1.96)
    assert p == pytest.approx(336 / 647) and lo < p < hi


def test_exports_missing_weight_and_practice_isolation(tmp_path):
    (tmp_path / "private").mkdir()
    strata = {
        "a": dict(phase="Identity", population=100, sample=2),
        "b": dict(phase="Typed relation", population=2, sample=2),
    }
    rows = [
        dict(reviewer=name, case=cid, phase=phase, stratum=h)
        for name in ["Reviewer-1", "Reviewer-2"]
        for cid, phase, h in [("C01", "Identity", "a"), ("C02", "Typed relation", "b")]
    ]
    (tmp_path / "private/design.json").write_text(
        json.dumps(
            dict(
                strata=strata,
                assignments=rows,
                reviewers={r["reviewer"]: dict(package=r["reviewer"]) for r in rows},
            )
        )
    )
    report = dict(
        evaluator="Reviewer-1",
        purpose=release.CONFIRM,
        packageSha256="Reviewer-1",
        cases=[
            dict(case="C01", phase="Identity", judgment=None),
            dict(case="C02", phase="Typed relation", judgment="Insufficient evidence"),
        ],
    )
    p = tmp_path / "return.json"
    p.write_text(json.dumps(report))
    res = release.results(tmp_path, [p])
    assert res["populations"]["Identity"]["Missing"]["proportion"] == 1
    assert (
        res["populations"]["Typed relation"]["Insufficient evidence"]["proportion"]
        == 0.5
    )
    assert not res["populations"]["Typed relation"]["meetsCriteria"]
    assert res["absentExports"] == ["Reviewer-2"]
    report["purpose"] = release.PRACTICE
    p.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="export"):
        release.results(tmp_path, [p])
