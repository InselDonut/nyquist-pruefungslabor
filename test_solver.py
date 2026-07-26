"""Regression tests for the two supplied Nyquist exam templates."""

from __future__ import annotations

import unittest

import sympy as sp

from solver import PRESETS, ProblemInput, analyze_problem


class NyquistSolverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        presets = list(PRESETS.values())
        cls.ws = analyze_problem(presets[0])
        cls.ss = analyze_problem(presets[1])

    def test_ws2526_symbolic_parts_crossings_and_gain_range(self) -> None:
        w = sp.Symbol("omega", real=True, nonnegative=True)
        kr = self.ws.gain
        self.assertIsNotNone(kr)
        denominator = (1 - 27 * w**2) ** 2 + w**2 * (19 - 9 * w**2) ** 2
        expected_real = 3 * kr * (1 - 27 * w**2) / denominator
        expected_imag = -3 * kr * w * (19 - 9 * w**2) / denominator

        self.assertEqual(sp.simplify(self.ws.real_expr - expected_real), 0)
        self.assertEqual(sp.simplify(self.ws.imag_expr - expected_imag), 0)

        crossing_by_kind = {crossing.kind: crossing for crossing in self.ws.crossings}
        imag_axis = crossing_by_kind["imag_axis"]
        real_axis = crossing_by_kind["real_axis"]
        self.assertEqual(sp.simplify(imag_axis.omega_exact - sp.sqrt(3) / 9), 0)
        self.assertEqual(
            sp.simplify(imag_axis.exact_value + sp.I * 27 * sp.sqrt(3) * kr / 56), 0
        )
        self.assertEqual(sp.simplify(real_axis.omega_exact - sp.sqrt(19) / 3), 0)
        self.assertEqual(sp.simplify(real_axis.exact_value + 3 * kr / 56), 0)

        self.assertEqual(self.ws.open_rhp_poles, 0)
        self.assertEqual(self.ws.winding_clockwise, 0)
        self.assertEqual(self.ws.closed_rhp_poles, 0)
        self.assertEqual(sp.simplify(self.ws.gain_critical_values[0][0] - sp.Rational(56, 3)), 0)
        self.assertTrue(self.ws.gain_intervals[0].stable)
        self.assertEqual(self.ws.gain_intervals[0].upper, "56/3")
        self.assertFalse(self.ws.gain_intervals[1].stable)
        self.assertEqual(self.ws.gain_intervals[1].winding_clockwise, 2)

    def test_ss25_table_phase_winding_and_closed_loop_poles(self) -> None:
        expected = sp.Rational(2, 1) / (
            (sp.Symbol("s") + 2)
            * (sp.Symbol("s") ** 2 + sp.Rational(3, 10) * sp.Symbol("s") + 1)
        )
        self.assertEqual(sp.simplify(self.ss.open_loop_expr - expected), 0)

        rows = {
            round(float(point.omega_numeric), 8): point
            for point in self.ss.support_points
            if isinstance(point.omega_numeric, float)
        }
        expected_table = {
            0.5: (1.2684, -25.3462),
            0.7: (1.7113, -41.6702),
            0.9: (2.7621, -79.0936),
            1.0: (2.9814, -116.5651),
            1.26: (1.2110, -179.4580),
            1.5: (0.6022, -197.0710),
        }
        for frequency, (magnitude, phase) in expected_table.items():
            row = rows[round(frequency, 8)]
            numeric_value = complex(row.value)
            self.assertAlmostEqual(abs(numeric_value), magnitude, places=3)
            self.assertAlmostEqual(float(row.phase_deg), phase, places=2)
        self.assertEqual(rows[0.5].magnitude_numeric, "1.268")
        self.assertEqual(rows[1.0].phase_deg, "-116.565")

        self.assertEqual(self.ss.open_rhp_poles, 0)
        self.assertEqual(self.ss.winding_clockwise, 2)
        self.assertEqual(self.ss.closed_rhp_poles, 2)
        self.assertIn("instabil", self.ss.stability)
        self.assertEqual(sum(pole.real > 0 for pole in self.ss.closed_loop_poles), 2)

    def test_caret_input_components_and_automatic_gain_detection(self) -> None:
        result = analyze_problem(
            ProblemInput(
                controller="K",
                plant="1/((s+1)*(s^2+2*s+2))",
                gain_symbol=None,
                plot_gain=1.0,
            )
        )
        self.assertEqual(str(result.gain), "K")
        self.assertEqual(result.open_rhp_poles, 0)

    def test_imaginary_axis_pole_pauses_ordinary_nyquist_conclusion(self) -> None:
        result = analyze_problem(ProblemInput(open_loop="1/s", support_frequencies=(1.0,)))
        self.assertIsNone(result.winding_clockwise)
        self.assertIn("暂停", result.stability)
        self.assertTrue(any("虚轴" in warning for warning in result.warnings))
        origin_row = next(point for point in result.support_points if point.omega == "0")
        self.assertIn("奇点", str(origin_row.value))

    def test_unstable_open_loop_uses_signed_nyquist_relation(self) -> None:
        result = analyze_problem(
            ProblemInput(open_loop="K/(s-1)", gain_symbol="K", plot_gain=2.0)
        )
        self.assertEqual(result.open_rhp_poles, 1)
        self.assertEqual(result.winding_clockwise, -1)
        self.assertEqual(result.closed_rhp_poles, 0)
        self.assertEqual(
            result.winding_clockwise,
            result.closed_rhp_poles - result.open_rhp_poles,
        )
        self.assertTrue(result.gain_intervals[1].stable)

    def test_zero_gain_preserves_the_open_loop_characteristic_denominator(self) -> None:
        result = analyze_problem(
            ProblemInput(
                open_loop="K/(s-1)",
                gain_symbol="K",
                plot_gain=0.0,
                positive_gain=False,
            )
        )
        self.assertEqual(result.plot_open_loop_expr, 0)
        self.assertEqual(result.open_rhp_poles, 1)
        self.assertEqual(result.closed_rhp_poles, 1)
        self.assertIn("instabil", result.stability)
        containing_zero = next(
            interval
            for interval in result.gain_intervals
            if interval.lower == "-infinity" and interval.upper == "1"
        )
        self.assertFalse(containing_zero.stable)

    def test_conjugate_expansion_keeps_a_real_denominator(self) -> None:
        _numerator, denominator = sp.fraction(self.ws.rationalized_expr)
        self.assertEqual(sp.simplify(sp.im(denominator)), 0)
        self.assertGreater(sp.Poly(denominator, sp.Symbol("omega", real=True, nonnegative=True)).degree(), 0)

    def test_rejects_multiple_symbols_nonproper_and_nonmultiplicative_gain(self) -> None:
        with self.assertRaisesRegex(ValueError, "一个待分析增益"):
            analyze_problem(ProblemInput(open_loop="K*T/(s+1)"))
        with self.assertRaisesRegex(ValueError, "严格真有理"):
            analyze_problem(ProblemInput(open_loop="(s+1)/(s+2)"))
        with self.assertRaisesRegex(ValueError, "单一增益"):
            analyze_problem(
                ProblemInput(open_loop="1/(s+K)", gain_symbol="K", plot_gain=1.0)
            )

    def test_plot_png_is_embedded_ready(self) -> None:
        exam_png = self.ss.make_plot_png(view="exam")
        full_png = self.ss.make_plot_png(view="full")
        self.assertTrue(exam_png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(full_png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(exam_png), 10_000)
        self.assertGreater(len(full_png), 10_000)
        self.assertNotEqual(exam_png, full_png)

    def test_exam_support_tables_match_both_exam_layouts(self) -> None:
        ss_tables = {table.kind: table for table in self.ss.exam_support_tables}
        self.assertEqual(
            ss_tables["magnitude_phase"].headers,
            ("0.01", "0.5", "0.7", "0.9", "1", "1.26", "1.5", "100"),
        )
        self.assertEqual(
            ss_tables["magnitude_phase"].rows[0][1],
            ("1", "1.268", "1.711", "2.762", "2.981", "1.211", "0.602", "0"),
        )
        self.assertEqual(ss_tables["magnitude_phase"].rows[1][1][6], "-197.07°")
        self.assertEqual(ss_tables["magnitude_phase"].rows[1][1][7], "-268.68°")
        self.assertTrue(all(point.source == "user" for point in self.ss.support_points))

        ws_tables = {table.kind: table for table in self.ws.exam_support_tables}
        self.assertEqual(
            ws_tables["real_imag"].headers,
            ("∞", "1.5", "1", "0.1", "0", "ω₁", "ω₂"),
        )
        self.assertEqual(
            ws_tables["real_imag"].rows[0][1],
            ("0", "-0.05·K_R", "-0.101·K_R", "0.533·K_R", "3·K_R", "0", "-0.054·K_R"),
        )
        self.assertEqual(
            ws_tables["real_imag"].rows[1][1],
            ("0", "0.002·K_R", "-0.039·K_R", "-1.381·K_R", "0", "-0.835·K_R", "0"),
        )
        self.assertIn("答案表", self.ws.problem.reference_note or "")

    def test_support_selection_order_deduplication_and_phase_are_independent(self) -> None:
        common = {
            "open_loop": "2/((s+2)*(s^2+0.3*s+1))",
            "include_origin": True,
            "include_infinity": True,
            "include_imag_axis_crossings": True,
            "include_real_axis_crossings": True,
        }
        result = analyze_problem(
            ProblemInput(support_frequencies=(1.5, 1.26, 0.0), **common)
        )
        self.assertEqual(
            tuple(point.omega for point in result.support_points),
            ("∞", "1.5", "1.26", "0", "ω₁", "ω₂"),
        )
        self.assertEqual(sum(point.omega == "0" for point in result.support_points), 1)
        self.assertIn("1.26", tuple(point.omega for point in result.support_points))
        self.assertIn("ω₂", tuple(point.omega for point in result.support_points))
        phase_15 = next(
            point.table_phase for point in result.support_points if point.omega == "1.5"
        )
        self.assertEqual(phase_15, "-197.07°")

        extreme = analyze_problem(
            ProblemInput(
                support_frequencies=(1e-12, 1.5, 1e12),
                include_origin=False,
                include_infinity=False,
                include_imag_axis_crossings=False,
                include_real_axis_crossings=False,
                open_loop=common["open_loop"],
            )
        )
        self.assertEqual(extreme.winding_clockwise, self.ss.winding_clockwise)
        self.assertEqual(extreme.closed_rhp_poles, self.ss.closed_rhp_poles)
        self.assertEqual(
            next(point.table_phase for point in extreme.support_points if point.omega == "1.5"),
            "-197.07°",
        )

    def test_direct_and_component_input_are_equivalent(self) -> None:
        direct = analyze_problem(
            ProblemInput(
                open_loop="2/((s+2)*(s^2+0.3*s+1))",
                support_frequencies=(0.5, 1.5),
                include_origin=False,
                include_infinity=False,
                include_imag_axis_crossings=False,
                include_real_axis_crossings=False,
            )
        )
        components = analyze_problem(
            ProblemInput(
                controller="2",
                plant="1/((s+2)*(s^2+0.3*s+1))",
                measurement="1",
                support_frequencies=(0.5, 1.5),
                include_origin=False,
                include_infinity=False,
                include_imag_axis_crossings=False,
                include_real_axis_crossings=False,
            )
        )
        self.assertEqual(sp.simplify(direct.open_loop_expr - components.open_loop_expr), 0)
        self.assertEqual(direct.winding_clockwise, components.winding_clockwise)
        self.assertEqual(direct.closed_rhp_poles, components.closed_rhp_poles)
        self.assertEqual(direct.exam_support_tables, components.exam_support_tables)


if __name__ == "__main__":
    unittest.main()
