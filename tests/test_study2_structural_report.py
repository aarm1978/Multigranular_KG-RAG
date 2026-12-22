"""Tracked-only checks for the accepted Study 2 reports."""
from fractions import Fraction
import re
import unittest

from src.evaluation import study2_structural_report as report


class StructuralReportTests(unittest.TestCase):
    def test_reproducible(self):
        """The checked-in report must regenerate identically on repeated reads."""
        for _ in range(2):
            self.assertEqual(report.REPORT.read_bytes(), report.render().encode())

    def test_source_integrity(self):
        """Reject digest drift and inconsistent revised counts or historical RR."""
        with self.assertRaisesRegex(ValueError, "Digest"):
            report.verified(report.REVISED, "0" * 64)
        stages, history = report.sources()
        self.assertEqual(tuple(stages), (10, 20, 30, 40, 50, 55, 60, 70))
        for view in report.VIEWS:
            row = stages[70]["views"][view]
            for key in ("nodes", "direct", "supplementalPreferredLabel", "relationalRichness"):
                with self.subTest(view=view, key=key), self.assertRaises(ValueError):
                    report.check_view({**row, key: row[key] + 1}, history[70]["variants"][view])

    def test_exact_sensitivity(self):
        """Order 20 would give 0.337748 if displayed incidence means were subtracted."""
        text = report.render()
        self.assertIn("+0.337749 (+16.524%)", text)
        full = Fraction(317694 + 664980, 203603)
        excluded = Fraction(255479 + 639094, 190902)
        change = report.delta(full, excluded)
        self.assertEqual(change, "-0.140389 (-2.909%)")
        self.assertIn("| 70 | 12,701 | 12,943 | 6.238120% | " + change, text)
        self.assertEqual(report.delta(Fraction(0), Fraction(1)), "+1.000000 (—)")

    def test_discovery_population(self):
        """Pool the eight classes at each order against both independent denominators."""
        _, history = report.sources()
        for view in report.VIEWS:
            counts = report.consolidation(history, view)
            self.assertEqual(counts["Tool"], (5766, 2488, 2488))
            self.assertEqual(counts["Eight discovery classes pooled"], (12101, 5760, 5760))
        text = report.render()
        for value in ("0.968468", "0.475994", "5.99%", "99.61%", "6,341 | 52.40%"):
            self.assertIn(value, text)

    def test_consolidation_drift(self):
        """Reject both a changed intermediate class and an incorrect saved pool."""
        for order in (55, 60, 70):
            _, history = report.sources()
            cr = history[order]["variants"]["full"]["metrics"]["consolidation"]
            item = cr["eightClassesCombined"] if order == 70 else cr["perEntityType"]["Tool"]
            item["uniqueCanonicalEntities"] += 1
            with self.subTest(order=order), self.assertRaises(ValueError):
                report.consolidation(history, "full")

    def test_synthesis_scope(self):
        """Preserve the reviewed nonstructural evidence and match the revised final rows."""
        current = (report.METRICS / "study2_intrinsic_evaluation.md").read_text()
        old = (report.METRICS / "study2_step16_intrinsic_evaluation.md").read_text()
        start = "## 2. Competency questions"
        end = "### Reproducibility"
        self.assertEqual(
            current[current.index(start) : current.index(end)],
            old[old.index(start) : old.index(end)],
        )
        stages, _ = report.sources()
        for view in report.VIEWS:
            row = stages[70]["views"][view]
            fields = (
                "nodes",
                "edges",
                "direct",
                "supplementalPreferredLabel",
                "totalInformativeAttributes",
            )
            values = [f"{row[key]:,}" for key in fields]
            values.extend(f"{row[key]:.6f}" for key in ("informationDensity", "relationalRichness"))
            self.assertIn(" | ".join(values), current)

    def test_local_navigation(self):
        """All report and index links must resolve locally without contacting external hosts."""
        index = (report.METRICS / "README.md").read_text()
        for path in (report.REPORT, report.METRICS / "study2_intrinsic_evaluation.md"):
            self.assertIn(f"({path.name})", index)
        for path in (
            report.REPORT,
            report.METRICS / "study2_intrinsic_evaluation.md",
            report.METRICS / "README.md",
        ):
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                if not link.startswith(("https:", "#")):
                    self.assertTrue((path.parent / link.split("#")[0]).exists(), link)
