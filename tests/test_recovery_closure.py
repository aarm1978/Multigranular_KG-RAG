"""Offline checks for the R6 decision ledger."""
from unittest import TestCase
from src.evaluation import recovery_closure as run


class ClosureTests(TestCase):
    """Exercise review boundaries without reconstructing any evaluation."""

    def setUp(self):
        """Create a synthetic observation for each original question."""
        self.rows = []
        for q in run.ev.cq.protocol().values():
            key = q["id"]
            if key == "E-15":
                self.rows.append(dict(id=key, execution="excluded"))
            else:
                self.rows.append(
                    dict(
                        id=key,
                        execution="ok",
                        outcome="pending review" if key in run.DECISIONS else "empty",
                        counts={},
                        review=[],
                    )
                )

    def test_derivation(self):
        """Totals follow the input even if every other result is empty."""
        result = run.survey(self.rows)
        self.assertEqual(result["summary"], dict(complete=2, partial=1, empty=22))
        self.assertNotIn("outcome", result["questions"][14])
        self.assertEqual(self.rows[11]["outcome"], "pending review")

    def test_extra_pending(self):
        """A new pending observation requires a new decision."""
        self.rows[24]["outcome"] = "pending review"
        with self.assertRaisesRegex(ValueError, "REVIEW_SCOPE"):
            run.survey(self.rows)

    def test_generic_boundary(self):
        """Release-specific documentation cannot fill a generic role."""
        rows = {i: dict(papers=int(i < 7), repositories=0, pages=0) for i in range(17)}
        q = dict(
            NWM=dict(generic=rows, release={"x": dict(papers=1, repositories=0, pages=1)}),
            counts=dict(completeReferents=0),
        )
        self.assertEqual(run.nwm(q)["generic"]["pages"], 0)
        rows[1]["pages"] = 1
        with self.assertRaisesRegex(ValueError, "NWM_SCOPE"):
            run.nwm(q)

    def test_saved_counts(self):
        """Compare the aggregate ledger to the underlying offline path checks."""
        record = run.st.load(run.st.OUT / "closure.json")
        rows = {q["id"]: q for q in record["questions"]}
        for key, fields in run.st.load(run.st.OUT / "facts.json")["competencyChecks"].items():
            for field, value in fields.items():
                self.assertEqual(rows[key]["counts"][field], value)
        self.assertEqual(rows["E-25"]["outcome"], "partial")
        self.assertEqual(record["neo4j"]["counts"]["edges"], record["rdf"]["summary"]["edges"])
