"""Check additive graph materialization and both structural metric views."""
from collections import Counter
from copy import deepcopy
import pytest
from src.evaluation import step14_materialization as prod


def fixture():
    """A source triple remains independently supported after a group hold."""
    nodes = [dict(id=x, **{"class": "Tool"}) for x in "abcd"]
    edge = dict(id="s", source="c", relation="hasComponent", target="d")
    source = dict(nodes=nodes, edges=[edge])
    graph = deepcopy(source)
    graph["nodes"].append(dict(id="G", **{"class": "Tool"}))
    graph["edges"].extend(
        dict(id=x, source=x, target="G", relation="consolidatesTo") for x in "ab"
    )
    groups = [
        dict(
            group="old", disposition="materialized", canonical="G", members=["a", "b"]
        ),
        dict(group="held", disposition="held", members=["c", "d"]),
    ]
    relations = [
        dict(triple=["c", "hasComponent", "d"], disposition="materialized", edge="s")
    ]
    return source, graph, groups, relations, []


def test_source_support_and_exact_memberships():
    prod.check_derivative(*fixture())


@pytest.mark.parametrize(
    "violation", ["extra_mapping", "lost_edge", "held_endpoint", "label_drift"]
)
def test_derivative_rejects_drift(violation):
    args = fixture()
    graph = args[1]
    if violation == "extra_mapping":
        graph["edges"].append(
            dict(id="bad", source="c", relation="consolidatesTo", target="G")
        )
    elif violation == "lost_edge":
        graph["edges"].pop(0)
    elif violation == "held_endpoint":
        args[3][0]["triple"][0] = "held"
    else:
        graph["nodes"][0]["preferredLabel"] = "unsupported"
    with pytest.raises(ValueError):
        prod.check_derivative(*args)


def test_logical_consolidation_counts_mapped_group_once():
    base = {
        v: {
            "metrics": {
                "consolidation": {
                    "perEntityType": {"Tool": prod.metrics.make_ratio_record(n, n)},
                    "global": prod.metrics.make_ratio_record(n, n),
                }
            }
        }
        for v, n in [("full", 10), ("fileInventoryExcluded", 8)]
    }
    after = deepcopy(base)
    prod.logical_metrics({"variants": base}, {"variants": after}, Counter(Tool=2))
    for v, n in [("full", 10), ("fileInventoryExcluded", 8)]:
        assert after[v]["metrics"]["consolidation"][
            "global"
        ] == prod.metrics.make_ratio_record(n - 2, n)
