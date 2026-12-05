"""Focused surface screening checks for the pre-materialization inventory."""
from src.annotation.alignment_review.closure import screen


def test_literal_and_nominal_labels():
    assert screen(["NWM"], ["NWM", "n.w.m."]) == [
        ["NWM", "NWM", "identical"], ["NWM", "n.w.m.", "nominal"]
    ]
    assert screen(["National Water Model (NWM)"], ["NWM"])
    assert screen(["HR2D model"], ["HR2D"])
    assert not screen(["NWM v2.1"], ["NWM v3.0"])
    assert not screen([""], [" "])
