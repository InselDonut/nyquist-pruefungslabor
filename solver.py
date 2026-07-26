#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Symbolic and numerical core for the Nyquist exam desktop tool.

The module intentionally keeps the public API small:

``ProblemInput``
    User supplied transfer functions and table settings.

``analyze_problem(problem)``
    Perform all six exam steps and return one ``AnalysisResult``.

``PRESETS``
    The two supplied SS25 and WS25/26 exam problems.
"""

from __future__ import annotations

import io
import math
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

import numpy as np
import sympy as sp


s = sp.Symbol("s")
omega = sp.Symbol("omega", real=True, nonnegative=True)

_ROOT_TOL = 1e-8
_WINDING_TOL = 0.08


@dataclass(frozen=True)
class ProblemInput:
    """Input data for one continuous-time, unity-negative-feedback problem."""

    name: str = "Eigene Nyquist-Aufgabe"
    open_loop: str | None = None
    controller: str | None = None
    plant: str | None = None
    measurement: str | None = "1"
    support_frequencies: Sequence[float] = ()
    substitutions: Mapping[str, float] = field(default_factory=dict)
    gain_symbol: str | None = None
    plot_gain: float = 1.0
    positive_gain: bool = True
    include_origin: bool = True
    include_infinity: bool = True
    include_imag_axis_crossings: bool = True
    include_real_axis_crossings: bool = True
    reference_note: str | None = None


@dataclass(frozen=True)
class AxisCrossing:
    kind: str
    label: str
    omega_exact: sp.Expr
    omega_numeric: float
    exact_value: sp.Expr
    value: complex
    real: float
    imag: float

    @property
    def omega(self) -> sp.Expr:
        return self.omega_exact


@dataclass(frozen=True)
class SupportPoint:
    source: str
    label: str
    omega: str
    omega_exact: str
    omega_numeric: float | str
    real: str
    imag: str
    magnitude: str
    real_numeric: float | str
    imag_numeric: float | str
    magnitude_numeric: float | str
    phase_deg: float | str
    value: complex | str
    table_real: str
    table_imag: str
    table_magnitude: str
    table_phase: str


@dataclass(frozen=True)
class ExamSupportTable:
    kind: str
    title: str
    headers: tuple[str, ...]
    rows: tuple[tuple[str, tuple[str, ...]], ...]


@dataclass(frozen=True)
class GainInterval:
    lower: str
    upper: str
    sample: float
    classification: str
    stable: bool
    winding_clockwise: int | None
    closed_rhp_poles: int


@dataclass
class AnalysisResult:
    problem: ProblemInput
    input_mode: str
    controller_expr: sp.Expr | None
    plant_expr: sp.Expr | None
    measurement_expr: sp.Expr | None
    open_loop_expr: sp.Expr
    open_loop_expanded: sp.Expr
    open_loop_factorized: sp.Expr
    gain: sp.Symbol | None
    plot_open_loop_expr: sp.Expr
    jw_expr: sp.Expr
    rationalized_expr: sp.Expr
    real_expr: sp.Expr
    imag_expr: sp.Expr
    magnitude_expr: sp.Expr
    phase_expr: sp.Expr
    crossings: tuple[AxisCrossing, ...]
    support_points: tuple[SupportPoint, ...]
    plot_omega: np.ndarray
    plot_values: np.ndarray
    open_loop_poles: tuple[complex, ...]
    closed_loop_poles: tuple[complex, ...]
    open_rhp_poles: int
    closed_rhp_poles: int
    winding_clockwise: int | None
    stability: str
    stability_reason: str
    gain_critical_values: tuple[tuple[sp.Expr, float, str], ...] = ()
    gain_intervals: tuple[GainInterval, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def title(self) -> str:
        return f"{self.problem.name} – Nyquist Prüfungsbericht / Nyquist 考试报告"

    @property
    def support_rows(self) -> tuple[SupportPoint, ...]:
        return self.support_points

    @property
    def exam_support_tables(self) -> tuple[ExamSupportTable, ...]:
        headers = tuple(point.omega for point in self.support_points)
        return (
            ExamSupportTable(
                kind="real_imag",
                title="Real- und Imaginärteil / 实部与虚部",
                headers=headers,
                rows=(
                    ("Re{G₀(jω)}", tuple(point.table_real for point in self.support_points)),
                    ("Im{G₀(jω)}", tuple(point.table_imag for point in self.support_points)),
                ),
            ),
            ExamSupportTable(
                kind="magnitude_phase",
                title="Betrag und Phase / 幅值与相位",
                headers=headers,
                rows=(
                    ("|G₀(jω)|", tuple(point.table_magnitude for point in self.support_points)),
                    ("φ(ω)", tuple(point.table_phase for point in self.support_points)),
                ),
            ),
        )

    def section_texts(self) -> OrderedDict[str, str]:
        """Return the six exam sections in display order."""

        model_lines = [
            f"题目 / Aufgabe: {self.problem.name}",
            f"输入方式 / Eingabe: {self.input_mode}",
        ]
        if self.controller_expr is not None:
            model_lines.append(f"G_R(s) = {_expr(self.controller_expr)}")
        if self.plant_expr is not None:
            model_lines.append(f"G_S(s) = {_expr(self.plant_expr)}")
        if self.measurement_expr is not None:
            model_lines.append(f"G_M(s) = {_expr(self.measurement_expr)}")
        model_lines.extend(
            [
                "",
                f"G_0(s), gekürzt / 约分后 = {_expr(self.open_loop_expr)}",
                f"G_0(s), ausmultipliziert / 展开 = {_expr(self.open_loop_expanded)}",
                f"G_0(s), faktorisiert / 因式分解 = {_expr(self.open_loop_factorized)}",
            ]
        )
        if self.gain is not None:
            assumption = f"{self.gain} > 0" if self.problem.positive_gain else f"{self.gain} ∈ R"
            model_lines.extend(
                [
                    "",
                    f"符号增益 / Symbolische Verstärkung: {assumption}",
                    f"绘图与当前数值判定采用 / Plotwert: {self.gain} = {self.problem.plot_gain:g}",
                ]
            )

        num_jw, den_jw = sp.fraction(sp.together(self.jw_expr))
        conjugate_den = sp.simplify(sp.conjugate(den_jw))
        real_imag_lines = [
            "代入 / Einsetzen: s = j*omega",
            f"G_0(j*omega) = {_expr(self.jw_expr)}",
            "",
            "共轭复数扩展 / Konjugiert komplexe Erweiterung:",
            f"G_0(j*omega) = ({_expr(num_jw)})/({_expr(den_jw)})"
            f" * ({_expr(conjugate_den)})/({_expr(conjugate_den)})",
            f"= {_expr(self.rationalized_expr)}",
            "",
            f"Re{{G_0(j*omega)}} = {_expr(self.real_expr)}",
            f"Im{{G_0(j*omega)}} = {_expr(self.imag_expr)}",
        ]

        magnitude_phase_lines = [
            "|G_0(j*omega)| = sqrt(Re^2 + Im^2)",
            f"= {_expr(self.magnitude_expr)}",
            "",
            "phi(omega) = atan2(Im{G_0}, Re{G_0})",
            f"= {_expr(self.phase_expr)}",
            "",
            "数值表中的相位按频率升序使用 unwrap 连续展开，避免 arctan 的象限错误。",
            "Die Tabellenphase wird mit atan2 berechnet und anschließend stetig entfaltet.",
        ]

        support_lines = [
            "两张考试表使用相同的频率列：Re/Im 与 Betrag/Phase 分开显示。",
            "用户频率保持输入顺序；只有勾选的自动点才会加入表格。",
            "",
        ]
        if self.crossings:
            for crossing in self.crossings:
                support_lines.append(
                    f"{crossing.label}: omega = {_expr(crossing.omega_exact)}"
                    f" ≈ {crossing.omega_numeric:.6g}, "
                    f"G_0(j*omega) = {_expr(crossing.exact_value)}"
                )
        else:
            support_lines.append("没有找到正频率坐标轴交点 / Keine positiven Achsenschnittpunkte.")
        support_lines.append("")
        support_lines.append(f"频率列数 / Anzahl Frequenzspalten: {len(self.support_points)}")

        plot_lines = [
            f"绘图开环 / Gezeichneter offener Kreis: G_0(s) = {_expr(self.plot_open_loop_expr)}",
            "考试答案视图只显示蓝色正频率支路 omega = 0 → ∞。",
            "完整 Nyquist 视图另显示橙色负频率共轭支路 omega = -∞ → 0。",
            "显示模式只影响图形；N、P、Z 和稳定性始终用完整 Nyquist 曲线计算。",
            "图中标出 -1+j0、方向箭头、起止点和坐标轴交点。",
        ]

        stability_lines = [
            f"P = {self.open_rhp_poles}  （开环右半平面极点 / offene RHP-Polstellen）",
            (
                f"N = {self.winding_clockwise}  （对 -1 的顺时针环绕数 / "
                "Umschlingungen im Uhrzeigersinn）"
                if self.winding_clockwise is not None
                else "N = 未定义 / nicht ausgewertet"
            ),
            f"Z = {self.closed_rhp_poles}  （闭环右半平面极点 / geschlossene RHP-Polstellen）",
        ]
        if self.winding_clockwise is not None:
            stability_lines.append(
                f"核验 / Kontrolle: N = Z - P = "
                f"{self.closed_rhp_poles} - {self.open_rhp_poles} = "
                f"{self.closed_rhp_poles - self.open_rhp_poles}"
            )
        stability_lines.extend(
            [
                "",
                f"结论 / Aussage: {self.stability}",
                self.stability_reason,
            ]
        )
        if self.gain_critical_values:
            stability_lines.extend(["", "临界增益 / Kritische Verstärkungen:"])
            for exact, numeric, description in self.gain_critical_values:
                stability_lines.append(
                    f"  {self.gain} = {_expr(exact)} ≈ {numeric:.6g}: {description}"
                )
        if self.gain_intervals:
            stability_lines.extend(["", "稳定区间检查 / Prüfung der Verstärkungsintervalle:"])
            for interval in self.gain_intervals:
                stability_lines.append(
                    f"  {interval.lower} < {self.gain} < {interval.upper}: "
                    f"{interval.classification}, N={_optional_int(interval.winding_clockwise)}, "
                    f"Z={interval.closed_rhp_poles}"
                )
        if self.warnings:
            stability_lines.extend(["", "提示 / Hinweise:"])
            stability_lines.extend(f"  - {warning}" for warning in self.warnings)

        return OrderedDict(
            (
                ("modellierung", "\n".join(model_lines)),
                ("real_imag", "\n".join(real_imag_lines)),
                ("betrag_phase", "\n".join(magnitude_phase_lines)),
                ("stuetzstellen", "\n".join(support_lines)),
                ("ortskurve", "\n".join(plot_lines)),
                ("auswertung", "\n".join(stability_lines)),
            )
        )

    def make_plot_png(self, view: str = "full") -> bytes:
        """Render the same Nyquist data used by the GUI into an in-memory PNG."""

        if view not in {"exam", "full"}:
            raise ValueError("view 必须是 'exam' 或 'full'。")

        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure

        figure = Figure(figsize=(8.6, 5.7), dpi=130, constrained_layout=True)
        FigureCanvasAgg(figure)
        axis = figure.add_subplot(111)
        values = np.asarray(self.plot_values, dtype=np.complex128)

        if values.size >= 2:
            axis.plot(
                values.real,
                values.imag,
                color="#245bd6",
                linewidth=1.8,
                label="omega: 0 -> infinity",
            )
            if view == "full":
                mirror = np.conjugate(values[::-1])
                axis.plot(
                    mirror.real,
                    mirror.imag,
                    color="#ef7d32",
                    linewidth=1.5,
                    label="omega: -infinity -> 0",
                )
            _add_arrow(axis, values, 0.30, "#245bd6")
            _add_arrow(axis, values, 0.72, "#245bd6")
            for crossing in self.crossings:
                axis.scatter(
                    [crossing.real],
                    [crossing.imag],
                    s=38,
                    facecolors="white",
                    edgecolors="#111827",
                    zorder=5,
                )

            combined_x = np.concatenate((values.real, np.array([-1.0, 0.0])))
            combined_y = (
                np.concatenate((values.imag, -values.imag, np.array([0.0])))
                if view == "full"
                else np.concatenate((values.imag, np.array([0.0])))
            )
            x_low, x_high = np.nanmin(combined_x), np.nanmax(combined_x)
            y_low, y_high = np.nanmin(combined_y), np.nanmax(combined_y)
            x_low = min(float(x_low), -1.0, 0.0)
            x_high = max(float(x_high), -1.0, 0.0)
            y_low = min(float(y_low), 0.0)
            y_high = max(float(y_high), 0.0)
            x_span = max(float(x_high - x_low), 1.0)
            y_span = max(float(y_high - y_low), 1.0)
            axis.set_xlim(float(x_low - 0.12 * x_span), float(x_high + 0.12 * x_span))
            axis.set_ylim(float(y_low - 0.12 * y_span), float(y_high + 0.12 * y_span))

        axis.scatter([-1], [0], marker="x", s=90, linewidths=2.2, color="#d2222d", zorder=6)
        axis.annotate("-1 + j0", xy=(-1, 0), xytext=(8, 9), textcoords="offset points")
        axis.axhline(0, color="#64748b", linewidth=0.9)
        axis.axvline(0, color="#64748b", linewidth=0.9)
        axis.grid(True, color="#d8dee9", linewidth=0.7, alpha=0.8)
        axis.set_xlabel("Re{G0(j*omega)}")
        axis.set_ylabel("Im{G0(j*omega)}")
        axis.set_title(
            "Nyquist-Ortskurve – vollständige Kurve"
            if view == "full"
            else "Nyquist-Ortskurve – Klausuransicht"
        )
        axis.set_aspect("equal", adjustable="box")
        if values.size >= 2:
            axis.legend(loc="best")

        buffer = io.BytesIO()
        figure.savefig(buffer, format="png")
        return buffer.getvalue()


PRESETS: OrderedDict[str, ProblemInput] = OrderedDict(
    (
        (
            "WS25/26 – Symbolischer Verstärkungsbereich",
            ProblemInput(
                name="WS25/26 – Nyquist mit K_R",
                open_loop="3*KR/((s+1)*(9*s^2+18*s+1))",
                support_frequencies=(1.5, 1.0, 0.1),
                gain_symbol="KR",
                plot_gain=1.0,
                positive_gain=True,
                include_origin=True,
                include_infinity=True,
                include_imag_axis_crossings=True,
                include_real_axis_crossings=True,
                reference_note=(
                    "给定 G₀(s) 重新计算得到 ImG₀(j0.1)≈−1.381·K_R、"
                    "ImG₀(j1)≈−0.039·K_R、ImG₀(j1.5)≈0.002·K_R；"
                    "这些值与答案表中的部分数值不一致。"
                ),
            ),
        ),
        (
            "SS25 – P-Regler K_P=2",
            ProblemInput(
                name="SS25 – Nyquist mit K_P=2",
                controller="2",
                plant="1/((s+2)*(s^2+0.3*s+1))",
                measurement="1",
                support_frequencies=(0.01, 0.5, 0.7, 0.9, 1.0, 1.26, 1.5, 100.0),
                plot_gain=1.0,
                positive_gain=True,
                include_origin=False,
                include_infinity=False,
                include_imag_axis_crossings=False,
                include_real_axis_crossings=False,
            ),
        ),
    )
)


def analyze_problem(problem: ProblemInput) -> AnalysisResult:
    """Perform the symbolic derivation and numerical Nyquist evaluation."""

    if not isinstance(problem, ProblemInput):
        raise TypeError("problem muss ein ProblemInput sein / problem 必须是 ProblemInput。")
    if not math.isfinite(float(problem.plot_gain)):
        raise ValueError("绘图增益必须是有限实数 / Plotverstärkung muss endlich sein.")
    if problem.positive_gain and float(problem.plot_gain) <= 0:
        raise ValueError("启用 K>0 假设时，绘图增益必须大于 0。")

    parsed = _parse_problem(problem)
    g0 = parsed["open_loop"]
    gain = parsed["gain"]

    numerator, denominator = sp.fraction(g0)
    num_poly = _poly(numerator, s, "分子 / Zähler")
    den_poly = _poly(denominator, s, "分母 / Nenner")
    if num_poly.degree() >= den_poly.degree():
        raise ValueError(
            "首版只支持严格真有理系统：deg(Zähler) < deg(Nenner)。"
            " / Nur streng echte Systeme werden unterstützt."
        )
    _validate_real_coefficients(num_poly, gain)
    _validate_real_coefficients(den_poly, gain)

    if gain is not None:
        quotient = sp.cancel(g0 / gain)
        if sp.simplify(sp.diff(quotient, gain)) != 0:
            raise ValueError(
                f"{gain} 必须只作为乘在整个开环上的单一增益出现。"
                " / Der symbolische Parameter muss eine reine Schleifenverstärkung sein."
            )

    plot_numerator = (
        sp.expand(numerator.subs(gain, problem.plot_gain)) if gain is not None else numerator
    )
    plot_denominator = (
        sp.expand(denominator.subs(gain, problem.plot_gain)) if gain is not None else denominator
    )
    plot_g0 = (
        sp.Integer(0)
        if sp.simplify(plot_numerator) == 0
        else sp.cancel(plot_numerator / plot_denominator)
    )
    if plot_g0.free_symbols - {s}:
        missing = ", ".join(sorted(str(symbol) for symbol in plot_g0.free_symbols - {s}))
        raise ValueError(f"仍有未赋值参数 / Fehlende Parameter: {missing}")

    jw_expr = sp.cancel(sp.together(g0.subs(s, sp.I * omega)))
    jw_num, jw_den = sp.fraction(jw_expr)
    conjugate_den = sp.simplify(sp.conjugate(jw_den))
    rationalized_num = sp.expand_complex(sp.expand(jw_num * conjugate_den))
    rationalized_den = sp.simplify(
        sp.expand_complex(sp.expand(jw_den * conjugate_den))
    )
    rationalized = sp.Mul(
        rationalized_num,
        sp.Pow(rationalized_den, -1, evaluate=False),
        evaluate=False,
    )
    real_expr = sp.factor(sp.simplify(sp.re(rationalized_num) / rationalized_den))
    imag_expr = sp.factor(sp.simplify(sp.im(rationalized_num) / rationalized_den))
    magnitude_expr = sp.factor(sp.simplify(sp.sqrt(real_expr**2 + imag_expr**2)))
    if gain is not None and problem.positive_gain:
        magnitude_expr = sp.refine(magnitude_expr, sp.Q.positive(gain))
    phase_expr = sp.atan2(imag_expr, real_expr)

    open_poles = tuple(_numeric_roots(plot_denominator))
    open_rhp = _count_rhp(open_poles)
    open_axis = _axis_poles(open_poles)

    closed_characteristic = sp.expand(plot_denominator + plot_numerator)
    closed_poles = tuple(_numeric_roots(closed_characteristic))
    closed_rhp = _count_rhp(closed_poles)
    closed_axis = _axis_poles(closed_poles)

    crossings = tuple(
        _find_axis_crossings(
            g0=g0,
            real_expr=real_expr,
            imag_expr=imag_expr,
            gain=gain,
            plot_gain=float(problem.plot_gain),
        )
    )
    # The analysis curve must not depend on the frequencies chosen for the
    # exam table. Otherwise adding a support point could change the winding
    # count and therefore the reported stability.
    plot_omega, plot_values = _sample_positive_curve(plot_g0, open_poles, ())

    warnings: list[str] = []
    winding: int | None
    if open_axis:
        winding = None
        warnings.append(
            "开环在虚轴上有极点，普通 Nyquist 路径经过奇点；已暂停环绕数和稳定性结论，"
            "需要使用修正绕行。"
        )
        stability = "nicht ausgewertet / 暂停判定"
        stability_reason = "普通 Nyquist 判据在虚轴极点处不能直接使用。"
    else:
        winding_raw = _clockwise_winding(plot_values)
        if winding_raw is None:
            winding = None
            warnings.append("数值曲线过于接近 -1，无法可靠取整环绕数。")
        else:
            winding = winding_raw

        if closed_axis:
            stability = "grenzstabil / 临界稳定"
            stability_reason = "闭环存在虚轴极点；Nyquist 曲线通过临界点 -1。"
            winding = None
        elif closed_rhp:
            stability = "instabil / 不稳定"
            stability_reason = f"闭环有 {closed_rhp} 个右半平面极点。"
        else:
            stability = "asymptotisch stabil / 渐近稳定"
            stability_reason = "闭环全部极点位于左半平面。"

        if winding is not None and winding != closed_rhp - open_rhp:
            warnings.append(
                f"数值环绕核验不一致：N={winding}，但 Z-P={closed_rhp-open_rhp}。"
                "请扩大频率范围或检查曲线是否接近 -1。"
            )

    critical_values: tuple[tuple[sp.Expr, float, str], ...] = ()
    gain_intervals: tuple[GainInterval, ...] = ()
    if gain is not None and not open_axis:
        critical_values, gain_intervals = _analyze_gain_intervals(
            g0=g0,
            gain=gain,
            positive_domain=problem.positive_gain,
            open_rhp=open_rhp,
            open_poles=open_poles,
        )

    support_points = tuple(
        _build_support_points(
            problem=problem,
            g0=g0,
            gain=gain,
            real_expr=real_expr,
            imag_expr=imag_expr,
            magnitude_expr=magnitude_expr,
            crossings=crossings,
            plot_omega=plot_omega,
            plot_values=plot_values,
        )
    )

    return AnalysisResult(
        problem=problem,
        input_mode=parsed["mode"],
        controller_expr=parsed["controller"],
        plant_expr=parsed["plant"],
        measurement_expr=parsed["measurement"],
        open_loop_expr=g0,
        open_loop_expanded=sp.cancel(sp.together(sp.expand(g0))),
        open_loop_factorized=sp.factor(g0),
        gain=gain,
        plot_open_loop_expr=plot_g0,
        jw_expr=jw_expr,
        rationalized_expr=rationalized,
        real_expr=real_expr,
        imag_expr=imag_expr,
        magnitude_expr=magnitude_expr,
        phase_expr=phase_expr,
        crossings=crossings,
        support_points=support_points,
        plot_omega=plot_omega,
        plot_values=plot_values,
        open_loop_poles=open_poles,
        closed_loop_poles=closed_poles,
        open_rhp_poles=open_rhp,
        closed_rhp_poles=closed_rhp,
        winding_clockwise=winding,
        stability=stability,
        stability_reason=stability_reason,
        gain_critical_values=critical_values,
        gain_intervals=gain_intervals,
        warnings=tuple(warnings),
    )


def _parse_problem(problem: ProblemInput) -> dict[str, object]:
    gain_name = (problem.gain_symbol or "").strip()
    if gain_name and not gain_name.replace("_", "a").isalnum():
        raise ValueError("增益符号无效 / Ungültiges Verstärkungssymbol.")
    gain = (
        sp.Symbol(gain_name, real=True, positive=True)
        if gain_name and problem.positive_gain
        else sp.Symbol(gain_name, real=True)
        if gain_name
        else None
    )

    real_symbols: dict[str, sp.Symbol] = {"s": s}
    if gain is not None:
        real_symbols[str(gain)] = gain
    for name in problem.substitutions:
        if name == gain_name:
            raise ValueError("待分析的增益不能同时在数值替换中赋值。")
        real_symbols[str(name)] = sp.Symbol(str(name), real=True)

    substitutions = {
        real_symbols[str(name)]: sp.Rational(str(value))
        for name, value in problem.substitutions.items()
    }

    if problem.open_loop and str(problem.open_loop).strip():
        mode = "direktes G_0(s) / 直接开环"
        g0 = _parse_expression(problem.open_loop, real_symbols).subs(substitutions)
        controller = plant = measurement = None
    else:
        mode = "G_R(s) * G_S(s) * G_M(s) / 分环节输入"
        if not problem.plant or not str(problem.plant).strip():
            raise ValueError("分环节输入时必须填写 G_S(s)。")
        controller = _parse_expression(problem.controller or "1", real_symbols).subs(substitutions)
        plant = _parse_expression(problem.plant, real_symbols).subs(substitutions)
        measurement = _parse_expression(problem.measurement or "1", real_symbols).subs(
            substitutions
        )
        g0 = controller * plant * measurement

    g0 = sp.cancel(sp.together(g0))
    free = g0.free_symbols - {s}
    if gain is None and len(free) == 1:
        original = next(iter(free))
        gain = (
            sp.Symbol(str(original), real=True, positive=True)
            if problem.positive_gain
            else sp.Symbol(str(original), real=True)
        )
        g0 = g0.xreplace({original: gain})
        if controller is not None:
            controller = controller.xreplace({original: gain})
        if plant is not None:
            plant = plant.xreplace({original: gain})
        if measurement is not None:
            measurement = measurement.xreplace({original: gain})
        free = {gain}

    allowed = {gain} if gain is not None else set()
    unexpected = free - allowed
    if unexpected:
        names = ", ".join(sorted(str(symbol) for symbol in unexpected))
        raise ValueError(
            f"只允许一个待分析增益；以下参数尚未赋值 / Mehrere freie Parameter: {names}"
        )
    if gain is not None and gain not in g0.free_symbols:
        raise ValueError(f"填写的增益符号 {gain} 没有出现在开环传递函数中。")

    return {
        "mode": mode,
        "controller": controller,
        "plant": plant,
        "measurement": measurement,
        "open_loop": sp.cancel(g0),
        "gain": gain,
    }


def _parse_expression(text: str, locals_dict: Mapping[str, sp.Symbol]) -> sp.Expr:
    normalized = str(text).strip().replace("^", "**")
    if not normalized:
        raise ValueError("传递函数不能为空 / Übertragungsfunktion darf nicht leer sein.")
    try:
        expression = sp.sympify(normalized, locals=dict(locals_dict), rational=True)
    except (sp.SympifyError, TypeError, ValueError) as exc:
        raise ValueError(f"无法解析表达式 / Ausdruck konnte nicht gelesen werden: {text}") from exc
    if expression.has(sp.zoo, sp.oo, -sp.oo, sp.nan):
        raise ValueError("表达式包含无穷或未定义值。")
    return sp.cancel(sp.together(expression))


def _poly(expression: sp.Expr, variable: sp.Symbol, label: str) -> sp.Poly:
    try:
        return sp.Poly(sp.expand(expression), variable)
    except sp.PolynomialError as exc:
        raise ValueError(f"{label} 不是关于 {variable} 的多项式。") from exc


def _validate_real_coefficients(poly: sp.Poly, gain: sp.Symbol | None) -> None:
    for coefficient in poly.all_coeffs():
        if sp.simplify(sp.im(coefficient)) != 0:
            raise ValueError("首版只支持实系数系统 / Nur Systeme mit reellen Koeffizienten.")
        remaining = coefficient.free_symbols - ({gain} if gain is not None else set())
        if remaining:
            names = ", ".join(sorted(str(symbol) for symbol in remaining))
            raise ValueError(f"多项式系数仍含未赋值参数: {names}")


def _numeric_roots(expression: sp.Expr) -> list[complex]:
    poly = _poly(expression, s, "特征多项式 / Charakteristisches Polynom")
    if poly.degree() <= 0:
        return []
    try:
        roots = sp.nroots(poly.as_expr(), n=30, maxsteps=300)
        return [complex(root) for root in roots]
    except Exception:
        # SymPy/MPMath use version-dependent convergence exception classes.
        coefficients = np.array([complex(sp.N(value, 18)) for value in poly.all_coeffs()])
        return [complex(value) for value in np.roots(coefficients)]


def _count_rhp(poles: Iterable[complex]) -> int:
    return sum(1 for pole in poles if pole.real > _ROOT_TOL)


def _axis_poles(poles: Iterable[complex]) -> tuple[complex, ...]:
    return tuple(pole for pole in poles if abs(pole.real) <= _ROOT_TOL)


def _positive_roots(expression: sp.Expr, variable: sp.Symbol) -> list[sp.Expr]:
    numerator, denominator = sp.fraction(sp.cancel(sp.together(expression)))
    if sp.simplify(numerator) == 0:
        return []
    polynomial = _poly(numerator, variable, "交点方程 / Schnittpunktgleichung")

    candidates: list[sp.Expr] = []
    try:
        solved = sp.solve(sp.Eq(polynomial.as_expr(), 0), variable)
    except (NotImplementedError, ValueError):
        solved = []
    for root in solved:
        try:
            numeric = complex(sp.N(root, 18))
        except (TypeError, ValueError):
            continue
        if abs(numeric.imag) <= 1e-8 and numeric.real > 1e-9:
            if abs(complex(sp.N(denominator.subs(variable, root), 18))) > 1e-10:
                candidates.append(sp.simplify(root))

    if len(candidates) < polynomial.degree():
        try:
            for root in sp.nroots(polynomial.as_expr(), n=25, maxsteps=300):
                numeric = complex(root)
                if abs(numeric.imag) <= 1e-8 and numeric.real > 1e-9:
                    candidates.append(sp.Float(numeric.real, 15))
        except Exception:
            # A failed high-degree symbolic/numerical solve is handled as
            # "no reliable automatic crossing" instead of crashing the tool.
            pass

    unique: list[sp.Expr] = []
    seen: list[float] = []
    for root in sorted(candidates, key=lambda item: float(sp.N(item))):
        numeric = float(sp.N(root))
        if not any(abs(numeric - value) <= 1e-7 * max(1.0, abs(value)) for value in seen):
            unique.append(root)
            seen.append(numeric)
    return unique


def _find_axis_crossings(
    *,
    g0: sp.Expr,
    real_expr: sp.Expr,
    imag_expr: sp.Expr,
    gain: sp.Symbol | None,
    plot_gain: float,
) -> list[AxisCrossing]:
    gain_sub = {gain: plot_gain} if gain is not None else {}
    roots: list[tuple[str, str, sp.Expr]] = []

    real_equation = real_expr.subs(gain, 1) if gain is not None else real_expr
    imag_equation = imag_expr.subs(gain, 1) if gain is not None else imag_expr
    roots.extend(
        ("imag_axis", "Re=0 / Schnitt mit Imaginärachse", root)
        for root in _positive_roots(real_equation, omega)
    )
    roots.extend(
        ("real_axis", "Im=0 / Schnitt mit Realachse", root)
        for root in _positive_roots(imag_equation, omega)
    )

    crossings: list[AxisCrossing] = []
    for kind, label, root in sorted(roots, key=lambda item: float(sp.N(item[2]))):
        exact_value = sp.simplify(g0.subs(s, sp.I * root))
        numeric_value = complex(sp.N(exact_value.subs(gain_sub), 18))
        crossings.append(
            AxisCrossing(
                kind=kind,
                label=label,
                omega_exact=sp.simplify(root),
                omega_numeric=float(sp.N(root)),
                exact_value=exact_value,
                value=numeric_value,
                real=float(numeric_value.real),
                imag=float(numeric_value.imag),
            )
        )
    return crossings


def _frequency_scale(
    poles: Sequence[complex], support_frequencies: Sequence[float]
) -> tuple[float, float]:
    values = [abs(pole) for pole in poles if abs(pole) > 1e-12]
    values.extend(float(value) for value in support_frequencies if float(value) > 0)
    if not values:
        values = [1.0]
    smallest = max(min(values), 1e-9)
    largest = max(values)
    return max(smallest * 1e-5, 1e-9), min(max(largest * 1e5, 1e4), 1e12)


def _sample_positive_curve(
    expression: sp.Expr,
    poles: Sequence[complex],
    support_frequencies: Sequence[float],
    points: int = 6000,
) -> tuple[np.ndarray, np.ndarray]:
    w_min, w_max = _frequency_scale(poles, support_frequencies)
    positive = np.logspace(math.log10(w_min), math.log10(w_max), points)
    has_origin_pole = any(abs(pole) <= 1e-8 for pole in poles)
    frequencies = positive if has_origin_pole else np.concatenate(([0.0], positive))

    function = sp.lambdify(omega, expression.subs(s, sp.I * omega), modules=["numpy"])
    raw = function(frequencies)
    values = np.asarray(raw, dtype=np.complex128)
    if values.ndim == 0:
        values = np.full(frequencies.shape, complex(values), dtype=np.complex128)
    finite = np.isfinite(values.real) & np.isfinite(values.imag)
    return frequencies[finite], values[finite]


def _clockwise_winding(positive_values: np.ndarray) -> int | None:
    if positive_values.size < 4:
        return None
    full_curve = np.concatenate((positive_values, np.conjugate(positive_values[::-1])))
    return_difference = 1.0 + full_curve
    distances = np.abs(return_difference)
    if not np.all(np.isfinite(distances)) or np.min(distances) < 1e-6:
        return None
    angles = np.unwrap(np.angle(return_difference))
    turns_clockwise = -(angles[-1] - angles[0]) / (2.0 * math.pi)
    rounded = int(round(float(turns_clockwise)))
    if abs(turns_clockwise - rounded) > _WINDING_TOL:
        return None
    return rounded


def _build_support_points(
    *,
    problem: ProblemInput,
    g0: sp.Expr,
    gain: sp.Symbol | None,
    real_expr: sp.Expr,
    imag_expr: sp.Expr,
    magnitude_expr: sp.Expr,
    crossings: Sequence[AxisCrossing],
    plot_omega: np.ndarray,
    plot_values: np.ndarray,
) -> list[SupportPoint]:
    entries: list[tuple[str, str, str, float, sp.Expr]] = []
    finite_entries: list[float] = []

    if problem.include_infinity:
        entries.append(("infinity", "omega -> infinity", "∞", math.inf, sp.oo))

    for value in problem.support_frequencies:
        numeric = float(value)
        if numeric < 0 or not math.isfinite(numeric):
            raise ValueError("支撑频率必须是有限非负数。")
        if any(_same_frequency(numeric, existing) for existing in finite_entries):
            continue
        entries.append(
            (
                "user",
                f"omega = {numeric:g}",
                f"{numeric:g}",
                numeric,
                sp.Rational(str(numeric)),
            )
        )
        finite_entries.append(numeric)

    if problem.include_origin and not any(
        _same_frequency(0.0, existing) for existing in finite_entries
    ):
        entries.append(("origin", "omega = 0", "0", 0.0, sp.Integer(0)))
        finite_entries.append(0.0)

    selected_crossings = [
        crossing
        for kind, enabled in (
            ("imag_axis", problem.include_imag_axis_crossings),
            ("real_axis", problem.include_real_axis_crossings),
        )
        if enabled
        for crossing in sorted(
            (item for item in crossings if item.kind == kind),
            key=lambda item: item.omega_numeric,
        )
    ]
    crossing_number = 1
    for crossing in selected_crossings:
        if any(
            _same_frequency(crossing.omega_numeric, existing)
            for existing in finite_entries
        ):
            continue
        source = "real_zero" if crossing.kind == "imag_axis" else "imag_zero"
        header = f"ω{_subscript(crossing_number)}"
        entries.append(
            (
                source,
                f"{header}: {crossing.label}",
                header,
                crossing.omega_numeric,
                crossing.omega_exact,
            )
        )
        finite_entries.append(crossing.omega_numeric)
        crossing_number += 1

    gain_sub = {gain: problem.plot_gain} if gain is not None else {}
    limit_value = sp.simplify(sp.limit(g0.subs(s, sp.I * omega), omega, sp.oo))
    limit_real = sp.simplify(sp.limit(real_expr, omega, sp.oo))
    limit_imag = sp.simplify(sp.limit(imag_expr, omega, sp.oo))
    limit_magnitude = sp.simplify(sp.limit(magnitude_expr, omega, sp.oo))

    rows: list[SupportPoint] = []
    for source, label, header, numeric_w, exact_w in entries:
        if source == "infinity":
            exact_value = limit_value
            real_exact = limit_real
            imag_exact = limit_imag
            magnitude_exact = limit_magnitude
        else:
            exact_value = sp.simplify(g0.subs(s, sp.I * exact_w))
            real_exact = sp.simplify(real_expr.subs(omega, exact_w))
            imag_exact = sp.simplify(imag_expr.subs(omega, exact_w))
            magnitude_exact = sp.simplify(magnitude_expr.subs(omega, exact_w))

        try:
            numeric_value = complex(sp.N(exact_value.subs(gain_sub), 18))
            if not (math.isfinite(numeric_value.real) and math.isfinite(numeric_value.imag)):
                raise ValueError
        except (TypeError, ValueError):
            numeric_value = None

        phase_deg = _continuous_phase_deg(
            numeric_value=numeric_value,
            frequency=numeric_w,
            plot_omega=plot_omega,
            plot_values=plot_values,
        )
        singular = "singulär / 奇点"
        rows.append(
            SupportPoint(
                source=source,
                label=label,
                omega=header,
                omega_exact="infinity" if source == "infinity" else _expr(exact_w),
                omega_numeric="infinity" if source == "infinity" else numeric_w,
                real=_expr(real_exact),
                imag=_expr(imag_exact),
                magnitude=_expr(magnitude_exact),
                real_numeric=(
                    _decimal(numeric_value.real) if numeric_value is not None else singular
                ),
                imag_numeric=(
                    _decimal(numeric_value.imag) if numeric_value is not None else singular
                ),
                magnitude_numeric=(
                    _decimal(abs(numeric_value)) if numeric_value is not None else singular
                ),
                phase_deg=(
                    _decimal(phase_deg) if phase_deg is not None else singular
                ),
                value=numeric_value if numeric_value is not None else singular,
                table_real=_table_scalar(
                    real_exact,
                    numeric_value.real if numeric_value is not None else None,
                    gain,
                    problem.positive_gain,
                ),
                table_imag=_table_scalar(
                    imag_exact,
                    numeric_value.imag if numeric_value is not None else None,
                    gain,
                    problem.positive_gain,
                ),
                table_magnitude=_table_scalar(
                    magnitude_exact,
                    abs(numeric_value) if numeric_value is not None else None,
                    gain,
                    problem.positive_gain,
                ),
                table_phase=_table_phase(phase_deg),
            )
        )
    return rows


def _same_frequency(left: float, right: float) -> bool:
    return abs(left - right) <= 1e-10 * max(1.0, abs(left), abs(right))


def _subscript(number: int) -> str:
    return str(number).translate(str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉"))


def _continuous_phase_deg(
    *,
    numeric_value: complex | None,
    frequency: float,
    plot_omega: np.ndarray,
    plot_values: np.ndarray,
) -> float | None:
    if numeric_value is None or plot_values.size == 0:
        return None

    curve_phase = np.unwrap(np.angle(plot_values))
    if math.isinf(frequency):
        return float(np.rad2deg(curve_phase[-1]))

    principal = float(np.angle(numeric_value))
    finite = (
        np.isfinite(plot_omega)
        & np.isfinite(plot_values.real)
        & np.isfinite(plot_values.imag)
    )
    frequencies = np.asarray(plot_omega[finite], dtype=float)
    phases = np.asarray(curve_phase[finite], dtype=float)
    if frequencies.size == 0:
        return float(np.rad2deg(principal))

    if frequency <= 0:
        reference = float(phases[0])
    else:
        positive = frequencies > 0
        if not np.any(positive):
            reference = float(phases[-1])
        else:
            log_frequencies = np.log(frequencies[positive])
            reference = float(
                np.interp(
                    math.log(frequency),
                    log_frequencies,
                    phases[positive],
                    left=phases[positive][0],
                    right=phases[positive][-1],
                )
            )
    turns = round((reference - principal) / (2.0 * math.pi))
    return float(np.rad2deg(principal + turns * 2.0 * math.pi))


def _table_scalar(
    exact_value: sp.Expr,
    numeric_value: float | None,
    gain: sp.Symbol | None,
    positive_gain: bool,
) -> str:
    if numeric_value is None or not math.isfinite(float(numeric_value)):
        return "—"
    if gain is not None and positive_gain and gain in exact_value.free_symbols:
        coefficient = sp.simplify(exact_value / gain)
        if not coefficient.free_symbols:
            try:
                coefficient_numeric = float(sp.N(coefficient, 18))
            except (TypeError, ValueError):
                pass
            else:
                return f"{_compact_decimal(coefficient_numeric, 3)}·{_gain_label(gain)}"
    return _compact_decimal(float(numeric_value), 3)


def _table_phase(value: float | None) -> str:
    return "—" if value is None else f"{_compact_decimal(value, 2)}°"


def _gain_label(gain: sp.Symbol) -> str:
    name = str(gain)
    return f"K_{name[1:]}" if len(name) > 1 and name.startswith("K") else name


def _compact_decimal(value: float, places: int) -> str:
    threshold = 0.5 * 10 ** (-places)
    normalized = 0.0 if abs(value) < threshold else float(value)
    return f"{normalized:.{places}f}".rstrip("0").rstrip(".")


def _analyze_gain_intervals(
    *,
    g0: sp.Expr,
    gain: sp.Symbol,
    positive_domain: bool,
    open_rhp: int,
    open_poles: Sequence[complex],
) -> tuple[tuple[tuple[sp.Expr, float, str], ...], tuple[GainInterval, ...]]:
    base = sp.cancel(g0 / gain)
    base_num, base_den = sp.fraction(base)
    base_jw = sp.cancel(base.subs(s, sp.I * omega))
    base_imag = sp.factor(sp.simplify(sp.im(base_jw)))
    candidates = [sp.Integer(0), *_positive_roots(base_imag, omega)]

    critical: list[tuple[sp.Expr, float, str]] = []
    for frequency in candidates:
        value = sp.simplify(base_jw.subs(omega, frequency))
        imaginary = complex(sp.N(value, 18)).imag
        real_exact = sp.simplify(sp.re(value))
        real_numeric = float(sp.N(real_exact))
        if abs(imaginary) > 1e-7 or abs(real_numeric) <= 1e-12:
            continue
        gain_exact = sp.simplify(-1 / real_exact)
        gain_numeric = float(sp.N(gain_exact))
        if positive_domain and gain_numeric <= 1e-10:
            continue
        description = (
            f"Nyquist 曲线在 omega={_expr(frequency)} 通过 -1；"
            "闭环处于稳定边界 / Stabilitätsgrenze."
        )
        critical.append((gain_exact, gain_numeric, description))

    critical.sort(key=lambda item: item[1])
    unique: list[tuple[sp.Expr, float, str]] = []
    for item in critical:
        if not unique or abs(item[1] - unique[-1][1]) > 1e-7 * max(1.0, abs(item[1])):
            unique.append(item)

    boundaries = [item[1] for item in unique]
    intervals: list[tuple[float | None, float | None]] = []
    if positive_domain:
        positive_boundaries = [value for value in boundaries if value > 0]
        lower = 0.0
        for upper in positive_boundaries:
            intervals.append((lower, upper))
            lower = upper
        intervals.append((lower, None))
    else:
        lower: float | None = None
        for upper in boundaries:
            intervals.append((lower, upper))
            lower = upper
        intervals.append((lower, None))

    def boundary_label(value: float | None) -> str:
        if value is None:
            return "infinity"
        if value == 0:
            return "0"
        for exact, numeric, _description in unique:
            if abs(value - numeric) <= 1e-8 * max(1.0, abs(numeric)):
                return _expr(exact)
        return f"{value:.8g}"

    evaluated: list[GainInterval] = []
    for lower, upper in intervals:
        sample = _interval_sample(lower, upper, positive_domain)
        expression = sp.cancel(base * sample)
        closed_poles = tuple(
            _numeric_roots(sp.expand(base_den + sp.Rational(str(sample)) * base_num))
        )
        z_count = _count_rhp(closed_poles)
        axis = _axis_poles(closed_poles)
        if axis:
            classification = "grenzstabil / 临界稳定"
        elif z_count:
            classification = "instabil / 不稳定"
        else:
            classification = "stabil / 稳定"
        _, values = _sample_positive_curve(expression, open_poles, ())
        winding = _clockwise_winding(values)
        evaluated.append(
            GainInterval(
                lower="-infinity" if lower is None else boundary_label(lower),
                upper=boundary_label(upper),
                sample=sample,
                classification=classification,
                stable=not axis and z_count == 0,
                winding_clockwise=winding,
                closed_rhp_poles=z_count,
            )
        )

    return tuple(unique), tuple(evaluated)


def _interval_sample(
    lower: float | None, upper: float | None, positive_domain: bool
) -> float:
    if lower is None and upper is None:
        return 1.0
    if lower is None:
        assert upper is not None
        return upper - max(1.0, abs(upper))
    if upper is None:
        if positive_domain and lower == 0:
            return 1.0
        return lower + max(1.0, abs(lower))
    if positive_domain and lower >= 0 and upper > 0:
        if lower == 0:
            return upper / 2.0
        return math.sqrt(lower * upper)
    return (lower + upper) / 2.0


def _expr(value: object) -> str:
    text = sp.sstr(value).replace("omega", "ω")
    return re.sub(r"(?<![A-Za-z0-9_])I(?![A-Za-z0-9_])", "j", text)


def _optional_int(value: int | None) -> str:
    return "—" if value is None else str(value)


def _decimal(value: float) -> str:
    return f"{float(value):.3f}"


def _add_arrow(axis: object, values: np.ndarray, fraction: float, color: str) -> None:
    if values.size < 8:
        return
    end = max(2, min(values.size - 1, int(values.size * fraction)))
    start = max(0, end - max(1, values.size // 100))
    axis.annotate(
        "",
        xy=(values[end].real, values[end].imag),
        xytext=(values[start].real, values[start].imag),
        arrowprops={"arrowstyle": "->", "color": color, "lw": 1.8},
    )


__all__ = [
    "AnalysisResult",
    "AxisCrossing",
    "ExamSupportTable",
    "GainInterval",
    "PRESETS",
    "ProblemInput",
    "SupportPoint",
    "analyze_problem",
]
