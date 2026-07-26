"""Independent standard-library tests for :mod:`report`."""

from __future__ import annotations

import base64
import unittest
from dataclasses import dataclass
from pathlib import Path

from report import write_html_report


_ONE_PIXEL_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "YAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


class CompleteResult:
    title = "<script>alert('unsafe')</script> Nyquist"
    plot_png = _ONE_PIXEL_PNG
    support_rows = (
        {
            "label": "ω = 0",
            "omega_exact": "0",
            "real": "3*K_R",
            "imag": "0",
        },
        {
            "label": "Re = 0",
            "omega_exact": "sqrt(3)/9",
            "real": "0",
            "imag": "-27*sqrt(3)*K_R/56",
        },
    )

    @staticmethod
    def section_texts():
        return {
            "modellierung": "G0(s) = 3*K_R / ((s+1)*(9*s^2+18*s+1))",
            "real_imag": "Re = ...\nIm = ...",
            "betrag_phase": "|G0| = ...\nφ = atan2(Im, Re)",
            "stuetzstellen": "Besondere Punkte / 特殊点",
            "ortskurve": "Positive und negative Frequenzäste.",
            "auswertung": "0 < K_R < 56/3 → stabil",
        }


@dataclass
class SupportPoint:
    label: str
    omega: str
    real: str
    imag: str
    magnitude: str
    phase_deg: str


class CompatibilityResult:
    section_texts = (
        "section one",
        "section two",
        "section three",
        "section four",
        "section five",
        "section six",
    )
    support_points = (
        SupportPoint("Stützpunkt", "1", "-1", "0", "1", "-180"),
    )

    @staticmethod
    def make_plot_png():
        return _ONE_PIXEL_PNG


@dataclass
class ExamTable:
    kind: str
    title: str
    headers: tuple[str, ...]
    rows: tuple[tuple[str, tuple[str, ...]], ...]


class ExamProblem:
    reference_note = "参考答案中的 Im 数值与 G0(s) 不一致。"


class ExamResult:
    problem = ExamProblem()
    requested_view = None
    exam_support_tables = (
        ExamTable(
            "real_imag",
            "Real- und Imaginärteil / 实部与虚部",
            tuple(str(value) for value in range(9)),
            (
                ("Re{G₀(jω)}", tuple(str(value) for value in range(9))),
                ("Im{G₀(jω)}", tuple(str(-value) for value in range(9))),
            ),
        ),
        ExamTable(
            "magnitude_phase",
            "Betrag und Phase / 幅值与相位",
            ("0.1", "1"),
            (("|G₀(jω)|", ("1.2", "0.5")), ("φ(ω)", ("-20°", "-180°"))),
        ),
    )

    @staticmethod
    def section_texts():
        return tuple(f"section {number}" for number in range(1, 7))

    def make_plot_png(self, *, view="full"):
        self.requested_view = view
        return _ONE_PIXEL_PNG


class ReportTests(unittest.TestCase):
    def output_path(self, name: str) -> Path:
        path = Path(__file__).resolve().parent / f".test_{name}.html"
        if path.exists():
            path.unlink()
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        return path

    def test_complete_report_is_offline_escaped_and_printable(self):
        target = self.output_path("complete")
        written = write_html_report(CompleteResult(), target)

        self.assertEqual(written.suffix, ".html")
        self.assertTrue(written.is_file())
        document = written.read_text(encoding="utf-8")

        for number in ("01", "02", "03", "04", "05", "06"):
            self.assertIn(f'data-section="{number}"', document)
        self.assertIn("Modellierung / 开环建模", document)
        self.assertIn("Nyquist-Auswertung / 稳定性", document)
        self.assertIn("sqrt(3)/9", document)
        self.assertIn("data:image/png;base64,", document)
        self.assertIn("@media print", document)
        self.assertIn("size: A4 landscape", document)
        self.assertIn("&lt;script&gt;", document)
        self.assertNotIn("<script", document.casefold())
        self.assertNotIn("http://", document)
        self.assertNotIn("https://", document)

    def test_sequence_sections_dataclass_rows_and_plot_method_are_supported(self):
        target = self.output_path("compatibility").with_suffix(".htm")
        self.addCleanup(lambda: target.unlink(missing_ok=True))
        written = write_html_report(CompatibilityResult(), target)
        document = written.read_text(encoding="utf-8")

        self.assertEqual(written, target)
        self.assertIn("section one", document)
        self.assertIn("section six", document)
        self.assertIn("Stützpunkt", document)
        self.assertIn("φ / °", document)
        self.assertIn("-180", document)
        self.assertIn("data:image/png;base64,", document)

    def test_mapping_result_and_invalid_plot_still_produce_a_report(self):
        result = {
            "title": "Mapping result",
            "sections": {"01": "Open loop", "06": "stabil"},
            "support_rows": {"ω=0": "1+j0"},
            "nyquist_png": b"not a png",
        }
        target = self.output_path("mapping")
        write_html_report(result, target)
        document = target.read_text(encoding="utf-8")

        self.assertIn("Open loop", document)
        self.assertIn("ω=0", document)
        self.assertIn("keine PNG-Ortskurve", document)
        self.assertNotIn("data:image/png;base64,", document)

    def test_exam_tables_warning_chunking_and_plot_view_are_exported(self):
        result = ExamResult()
        target = self.output_path("exam_tables")
        write_html_report(result, target, plot_view="exam")
        document = target.read_text(encoding="utf-8")

        self.assertEqual(result.requested_view, "exam")
        self.assertIn("Real- und Imaginärteil / 实部与虚部", document)
        self.assertIn("Betrag und Phase / 幅值与相位", document)
        self.assertIn("Musterlösung 勘误提示", document)
        self.assertIn("Klausuransicht", document)
        self.assertGreaterEqual(document.count("exam-support-table"), 3)
        self.assertNotIn("http://", document)
        self.assertNotIn("https://", document)

    def test_invalid_plot_view_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "plot_view"):
            write_html_report(ExamResult(), self.output_path("bad_view"), plot_view="other")


if __name__ == "__main__":
    unittest.main()
