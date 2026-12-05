"""Bounded production recommendations must resolve to their original cases and witnesses."""
from copy import deepcopy

import pytest
from src.evaluation import step14_final_quality_review as review


def fixture():
    """Return a single directed target alongside a context-only referent."""
    binding = dict(
        cases={
            "T1": dict(
                key=["a", "hasComponent", "b"],
                referents=["R1", "R2"],
                members=["O1", "O2"],
                localExtraction=False,
                sideEvidence=[["E1"], ["E2"]],
            )
        },
        referents={"R1": "a", "R2": "b", "R3": "context"},
        occurrences={"O1": "left", "O2": "right"},
        evidence={"E1": {"occurrence": "left"}, "E2": {"occurrence": "right"}},
    )
    item = dict(
        case="T1",
        disposition="correct_semantic_conflict",
        changeScope="typed_relation",
        affectedReferents=["R1", "R2"],
        affectedOccurrences=["O1", "O2"],
        evidence=["E1", "E2"],
        proposedPreferredLabel=None,
        recommendation="Withdraw the specified directed triple.",
    )
    return item, binding


def test_reversible_prospective_change():
    item, b = fixture()
    original = deepcopy(b)
    (row,) = review.validate(dict(findings=[item]), b)
    assert row["target"] == ["a", "hasComponent", "b"] and row["occurrences"] == [
        "left",
        "right",
    ]
    assert (
        row["citations"] == [b["evidence"]["E1"], b["evidence"]["E2"]] and b == original
    )
    item.update(
        disposition="refine_preferred_label",
        changeScope="label",
        affectedReferents=["R1"],
        affectedOccurrences=["O1"],
        proposedPreferredLabel="Specific release",
    )
    assert review.validate(dict(findings=[item]), b)[0]["referents"] == ["a"]


@pytest.mark.parametrize(
    "change",
    [
        dict(affectedReferents=["R3"]),
        dict(case="context-only"),
        dict(evidence=["E1"]),
        dict(affectedOccurrences=["O1"]),
        dict(changeScope="membership"),
        dict(changeScope="local_extraction"),
    ],
)
def test_scope_and_evidence_fail_closed(change):
    item, b = fixture()
    with pytest.raises(ValueError):
        review.validate(dict(findings=[dict(item, **change)]), b)


def test_no_silent_omissions():
    _, b = fixture()
    with pytest.raises(ValueError, match="MISSING_TARGET"):
        review.validate(dict(findings=[]), b)
