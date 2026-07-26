#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Nyquist 考试做题工具的 Tkinter 桌面界面。"""

from __future__ import annotations

import math
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError as exc:  # pragma: no cover - depends on the local Python installation
    raise SystemExit(
        "Tkinter 未安装，无法创建桌面窗口。\n"
        "Tkinter ist nicht installiert. Bitte Python mit 'tcl/tk and IDLE' installieren."
    ) from exc


APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

try:
    import matplotlib as mpl
    import numpy as np
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.figure import Figure

    from solver import PRESETS, ProblemInput, analyze_problem
    from report import write_html_report
except ImportError as exc:  # pragma: no cover - 仅用于给最终用户更清楚的启动提示
    raise SystemExit(
        "Nyquist 工具文件不完整或依赖尚未安装。\n"
        "请确认 solver.py、report.py 与 app.py 位于同一目录，并安装 requirements.txt。\n"
        f"原始错误：{exc}"
    ) from exc


mpl.rcParams["font.sans-serif"] = [
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "SimHei",
    "DejaVu Sans",
]
mpl.rcParams["axes.unicode_minus"] = False

APP_TITLE = "Nyquist Prüfungslabor / Nyquist 考试做题工具"
CUSTOM_PRESET = "Eigene Aufgabe / 自定义题目"
TAB_SPECS = (
    ("01", "Modellierung / 开环建模", ("modell", "建模", "open loop")),
    ("02", "Real- und Imaginärteil / 实部与虚部", ("real", "imag", "实部")),
    ("03", "Betrag und Phase / 幅值与相位", ("betrag", "phase", "幅值")),
    ("04", "Stützstellen / 支撑点", ("stütz", "stuetz", "支撑")),
    ("05", "Ortskurve / Nyquist 曲线", ("ortskurve", "plot", "曲线")),
    ("06", "Nyquist-Auswertung / 稳定性", ("auswertung", "stabil", "稳定")),
)


def _value(source: Any, name: str, default: Any = None) -> Any:
    """同时兼容 dataclass、普通对象和字典。"""

    if source is None:
        return default
    if isinstance(source, Mapping):
        return source.get(name, default)
    return getattr(source, name, default)


def _display(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        if math.isfinite(value):
            return f"{value:.6g}"
        return str(value)
    return str(value)


def _parse_assignments(text: str) -> dict[str, float]:
    """解析 ``K=2, T=0.5``，只接受能够转成实数的替换值。"""

    text = text.strip()
    if not text:
        return {}

    result: dict[str, float] = {}
    chunks = [item.strip() for item in re.split(r"[,;\n]+", text) if item.strip()]
    for chunk in chunks:
        if "=" not in chunk:
            raise ValueError(f"参数“{chunk}”缺少等号，例如 T=0.5。")
        name, raw_value = (part.strip() for part in chunk.split("=", 1))
        if not re.fullmatch(r"[A-Za-z_]\w*", name):
            raise ValueError(f"参数名“{name}”无效。请使用字母、数字和下划线。")
        try:
            number = float(raw_value)
        except ValueError as exc:
            raise ValueError(f"参数 {name} 的值“{raw_value}”不是实数。") from exc
        if not math.isfinite(number):
            raise ValueError(f"参数 {name} 必须是有限实数。")
        result[name] = number
    return result


def _parse_frequencies(text: str) -> tuple[float, ...]:
    text = text.strip()
    if not text:
        return ()

    values: list[float] = []
    for item in re.split(r"[,;\s]+", text):
        if not item:
            continue
        try:
            value = float(item)
        except ValueError as exc:
            raise ValueError(f"支撑频率“{item}”无效。请使用数值，例如 0.1。") from exc
        if not math.isfinite(value) or value < 0:
            raise ValueError("支撑频率必须是有限的非负数。")
        values.append(value)
    return tuple(dict.fromkeys(values))


def _format_assignments(values: Mapping[Any, Any] | None) -> str:
    if not values:
        return ""
    return ", ".join(f"{key}={_display(value)}" for key, value in values.items())


def _format_frequencies(values: Iterable[Any] | None) -> str:
    if not values:
        return ""
    return ", ".join(_display(float(value)) for value in values)


class ScrollableText(ttk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        self.text = tk.Text(
            self,
            wrap="word",
            relief="flat",
            borderwidth=0,
            padx=18,
            pady=14,
            font=("Segoe UI", 10),
            background="#ffffff",
            foreground="#172033",
            insertbackground="#172033",
        )
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scrollbar.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.text.tag_configure(
            "heading", font=("Segoe UI Semibold", 13), foreground="#163b74", spacing3=10
        )
        self.text.tag_configure(
            "formula",
            font=("Consolas", 10),
            background="#f3f6fb",
            lmargin1=14,
            lmargin2=14,
            rmargin=14,
            spacing1=6,
            spacing3=6,
        )
        self.text.configure(state="disabled")

    def set_content(self, heading: str, content: str) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", heading + "\n", "heading")
        self.text.insert("end", (content or "暂无结果。").strip() + "\n", "formula")
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)


class ExamMatrixTable(ttk.LabelFrame):
    """Small horizontal table with frequencies as columns."""

    def __init__(self, master: tk.Misc, title: str) -> None:
        super().__init__(master, text=title, style="Section.TLabelframe")
        self.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(self, show="headings", height=2, selectmode="browse")
        scrollbar = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(xscrollcommand=scrollbar.set)
        self.tree.grid(row=0, column=0, sticky="ew")
        scrollbar.grid(row=1, column=0, sticky="ew", pady=(5, 0))

    def render(self, table: Any | None) -> None:
        self.tree.delete(*self.tree.get_children())
        headers = tuple(_value(table, "headers", ())) if table is not None else ()
        rows = tuple(_value(table, "rows", ())) if table is not None else ()
        columns = ("metric", *(f"frequency_{index}" for index in range(len(headers))))
        self.tree.configure(columns=columns)
        self.tree.heading("metric", text="ω")
        self.tree.column("metric", width=165, minwidth=135, anchor="center", stretch=False)
        for index, header in enumerate(headers):
            column = f"frequency_{index}"
            self.tree.heading(column, text=_display(header))
            self.tree.column(column, width=115, minwidth=90, anchor="center", stretch=True)
        for label, values in rows:
            self.tree.insert(
                "",
                "end",
                values=(_display(label), *(_display(value) for value in values)),
            )
        if not headers:
            self.tree.insert("", "end", values=("暂无支撑频率",))


class NyquistExamApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1360x900")
        self.root.minsize(1050, 720)

        self.result: Any | None = None
        self.text_tabs: dict[str, ScrollableText] = {}
        self.plot_figure: Figure | None = None
        self.plot_canvas: FigureCanvasTkAgg | None = None

        self._create_style()
        self._create_variables()
        self._create_layout()
        self._load_initial_preset()

    def _create_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure(".", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 19), foreground="#12335f")
        style.configure("Subtitle.TLabel", foreground="#61718a")
        style.configure("Section.TLabelframe", padding=10)
        style.configure("Section.TLabelframe.Label", font=("Segoe UI Semibold", 10))
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 10), padding=(16, 8))
        style.configure("Status.TLabel", foreground="#53627a")
        style.configure("Warning.TLabel", foreground="#9a5a00", background="#fff7df")
        style.configure("Treeview", rowheight=28)
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 9))

    def _create_variables(self) -> None:
        self.preset_var = tk.StringVar()
        self.task_name_var = tk.StringVar(value="Eigene Nyquist-Aufgabe")
        self.mode_var = tk.StringVar(value="direct")
        self.g0_var = tk.StringVar(value="1/((s+1)*(s+2))")
        self.gr_var = tk.StringVar(value="1")
        self.gs_var = tk.StringVar(value="1/((s+1)*(s+2))")
        self.gm_var = tk.StringVar(value="1")
        self.substitutions_var = tk.StringVar()
        self.frequencies_var = tk.StringVar(value="0.01, 0.1, 0.5, 1, 1.5, 10")
        self.gain_symbol_var = tk.StringVar()
        self.positive_gain_var = tk.BooleanVar(value=True)
        self.plot_gain_var = tk.StringVar(value="1")
        self.include_origin_var = tk.BooleanVar(value=False)
        self.include_infinity_var = tk.BooleanVar(value=False)
        self.include_imag_axis_var = tk.BooleanVar(value=False)
        self.include_real_axis_var = tk.BooleanVar(value=False)
        self.plot_view_var = tk.StringVar(value="exam")
        self.current_reference_note: str | None = None
        self.status_var = tk.StringVar(value="请选择预设或输入题目。")

    def _create_layout(self) -> None:
        header = ttk.Frame(self.root, padding=(18, 12, 18, 8))
        header.pack(fill="x")
        ttk.Label(header, text="Nyquist Prüfungslabor", style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            header,
            text="按考试步骤模块化计算 · 中文说明 + deutsche Fachbegriffe",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        header.columnconfigure(0, weight=1)

        panes = ttk.Panedwindow(self.root, orient="vertical")
        panes.pack(fill="both", expand=True, padx=14, pady=(0, 12))

        input_area = ttk.Frame(panes)
        result_area = ttk.Frame(panes)
        panes.add(input_area, weight=0)
        panes.add(result_area, weight=1)

        self._create_input_area(input_area)
        self._create_result_area(result_area)

    def _create_input_area(self, parent: ttk.Frame) -> None:
        preset_frame = ttk.LabelFrame(
            parent, text="Aufgabe / 题目", style="Section.TLabelframe"
        )
        preset_frame.pack(fill="x", pady=(0, 8))
        preset_frame.columnconfigure(3, weight=1)

        ttk.Label(preset_frame, text="预设 / Vorlage").grid(row=0, column=0, sticky="w")
        preset_names = [CUSTOM_PRESET, *list(PRESETS.keys())]
        self.preset_combo = ttk.Combobox(
            preset_frame,
            textvariable=self.preset_var,
            values=preset_names,
            state="readonly",
            width=24,
        )
        self.preset_combo.grid(row=0, column=1, sticky="ew", padx=(8, 18))
        self.preset_combo.bind("<<ComboboxSelected>>", self._on_preset_changed)

        ttk.Label(preset_frame, text="题目名称 / Bezeichnung").grid(
            row=0, column=2, sticky="w"
        )
        ttk.Entry(preset_frame, textvariable=self.task_name_var).grid(
            row=0, column=3, sticky="ew", padx=(8, 0)
        )

        transfer_frame = ttk.LabelFrame(
            parent, text="Übertragungsfunktionen / 传递函数", style="Section.TLabelframe"
        )
        transfer_frame.pack(fill="x", pady=(0, 8))
        transfer_frame.columnconfigure(1, weight=1)
        transfer_frame.columnconfigure(3, weight=1)

        radio_frame = ttk.Frame(transfer_frame)
        radio_frame.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 7))
        ttk.Radiobutton(
            radio_frame,
            text="直接输入 G₀(s)",
            variable=self.mode_var,
            value="direct",
            command=self._update_mode,
        ).pack(side="left")
        ttk.Radiobutton(
            radio_frame,
            text="分别输入 Gᵣ(s) · Gₛ(s) · Gₘ(s)",
            variable=self.mode_var,
            value="components",
            command=self._update_mode,
        ).pack(side="left", padx=(22, 0))
        ttk.Label(
            radio_frame, text="（幂可写 s^2 或 s**2；乘法请写 *）", style="Subtitle.TLabel"
        ).pack(side="left", padx=(22, 0))

        self.direct_frame = ttk.Frame(transfer_frame)
        self.direct_frame.grid(row=1, column=0, columnspan=4, sticky="ew")
        self.direct_frame.columnconfigure(1, weight=1)
        ttk.Label(self.direct_frame, text="G₀(s) =").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.direct_frame, textvariable=self.g0_var).grid(
            row=0, column=1, sticky="ew", padx=(8, 0)
        )

        self.components_frame = ttk.Frame(transfer_frame)
        self.components_frame.grid(row=2, column=0, columnspan=4, sticky="ew")
        for column in (1, 3, 5):
            self.components_frame.columnconfigure(column, weight=1)
        ttk.Label(self.components_frame, text="Gᵣ(s) =").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.components_frame, textvariable=self.gr_var).grid(
            row=0, column=1, sticky="ew", padx=(6, 15)
        )
        ttk.Label(self.components_frame, text="Gₛ(s) =").grid(row=0, column=2, sticky="w")
        ttk.Entry(self.components_frame, textvariable=self.gs_var).grid(
            row=0, column=3, sticky="ew", padx=(6, 15)
        )
        ttk.Label(self.components_frame, text="Gₘ(s) =").grid(row=0, column=4, sticky="w")
        ttk.Entry(self.components_frame, textvariable=self.gm_var).grid(
            row=0, column=5, sticky="ew", padx=(6, 0)
        )

        options = ttk.LabelFrame(
            parent, text="Parameter und Stützstellen / 参数与支撑点", style="Section.TLabelframe"
        )
        options.pack(fill="x", pady=(0, 8))
        for column in (1, 3):
            options.columnconfigure(column, weight=1)

        ttk.Label(options, text="数值替换 / Substitutionen").grid(row=0, column=0, sticky="w")
        ttk.Entry(options, textvariable=self.substitutions_var).grid(
            row=0, column=1, sticky="ew", padx=(8, 18)
        )
        ttk.Label(options, text="例：T=0.5, a=2", style="Subtitle.TLabel").grid(
            row=0, column=2, sticky="w"
        )

        ttk.Label(options, text="支撑频率 ω / Stützfrequenzen").grid(
            row=1, column=0, sticky="w", pady=(7, 0)
        )
        ttk.Entry(options, textvariable=self.frequencies_var).grid(
            row=1, column=1, columnspan=2, sticky="ew", padx=(8, 18), pady=(7, 0)
        )
        ttk.Label(
            options,
            text="顺序保持不变；勾选后按考试表顺序补充特殊点。",
            style="Subtitle.TLabel",
        ).grid(row=2, column=0, columnspan=3, sticky="w", pady=(5, 2))

        special_frame = ttk.Frame(options)
        special_frame.grid(row=3, column=0, columnspan=4, sticky="w", pady=(2, 0))
        ttk.Label(special_frame, text="特殊点 / Besondere Punkte:").pack(side="left")
        ttk.Checkbutton(
            special_frame, text="ω = 0", variable=self.include_origin_var
        ).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(
            special_frame, text="ω → ∞", variable=self.include_infinity_var
        ).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(
            special_frame,
            text="Re G₀ = 0（虚轴交点）",
            variable=self.include_imag_axis_var,
        ).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(
            special_frame,
            text="Im G₀ = 0（实轴交点）",
            variable=self.include_real_axis_var,
        ).pack(side="left", padx=(12, 0))

        gain_frame = ttk.Frame(options)
        gain_frame.grid(row=0, column=3, rowspan=3, sticky="e")
        ttk.Label(gain_frame, text="增益符号").grid(row=0, column=0, sticky="w")
        ttk.Entry(gain_frame, textvariable=self.gain_symbol_var, width=9).grid(
            row=0, column=1, padx=(6, 12)
        )
        ttk.Checkbutton(
            gain_frame, text="假设 K > 0", variable=self.positive_gain_var
        ).grid(row=0, column=2, padx=(0, 14))
        ttk.Label(gain_frame, text="绘图增益").grid(row=0, column=3, sticky="w")
        ttk.Entry(gain_frame, textvariable=self.plot_gain_var, width=9).grid(
            row=0, column=4, padx=(6, 0)
        )

        actions = ttk.Frame(parent)
        actions.pack(fill="x", pady=(0, 8))
        self.calculate_button = ttk.Button(
            actions, text="重新计算 / Berechnen", style="Accent.TButton", command=self.calculate
        )
        self.calculate_button.pack(side="left")
        self.export_button = ttk.Button(
            actions, text="导出离线 HTML / Bericht speichern", command=self.export_html
        )
        self.export_button.pack(side="left", padx=(8, 0))
        self.export_button.state(["disabled"])
        ttk.Label(actions, textvariable=self.status_var, style="Status.TLabel").pack(
            side="left", padx=(16, 0)
        )

        self._update_mode()

    def _create_result_area(self, parent: ttk.Frame) -> None:
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True)

        for number, title, _keywords in TAB_SPECS:
            if number == "04":
                frame = self._create_support_tab(self.notebook)
            elif number == "05":
                frame = self._create_plot_tab(self.notebook)
            else:
                frame = ScrollableText(self.notebook)
                self.text_tabs[number] = frame
            self.notebook.add(frame, text=f"{number}  {title}")

    def _create_support_tab(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=10)
        frame.columnconfigure(0, weight=1)

        self.support_summary = ScrollableText(frame)
        self.support_summary.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.support_summary.configure(height=105)

        self.support_warning_var = tk.StringVar()
        self.support_warning_label = ttk.Label(
            frame,
            textvariable=self.support_warning_var,
            style="Warning.TLabel",
            padding=(12, 9),
            wraplength=1180,
        )
        self.support_warning_label.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.support_warning_label.grid_remove()

        self.real_imag_table = ExamMatrixTable(
            frame, "Real- und Imaginärteil / 实部与虚部"
        )
        self.real_imag_table.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self.magnitude_phase_table = ExamMatrixTable(
            frame, "Betrag und Phase / 幅值与相位"
        )
        self.magnitude_phase_table.grid(row=3, column=0, sticky="ew")
        return frame

    def _create_plot_tab(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=8)
        frame.rowconfigure(2, weight=1)
        frame.columnconfigure(0, weight=1)

        mode_frame = ttk.Frame(frame)
        mode_frame.grid(row=0, column=0, sticky="w", padx=6, pady=(2, 4))
        ttk.Label(mode_frame, text="显示模式 / Ansicht:").pack(side="left")
        ttk.Radiobutton(
            mode_frame,
            text="考试答案视图（ω ≥ 0）",
            variable=self.plot_view_var,
            value="exam",
            command=self._on_plot_view_changed,
        ).pack(side="left", padx=(12, 0))
        ttk.Radiobutton(
            mode_frame,
            text="完整 Nyquist 视图（±ω）",
            variable=self.plot_view_var,
            value="full",
            command=self._on_plot_view_changed,
        ).pack(side="left", padx=(16, 0))

        self.plot_note_var = tk.StringVar(value="计算后默认显示考试答案视图。")
        ttk.Label(frame, textvariable=self.plot_note_var, style="Status.TLabel").grid(
            row=1, column=0, sticky="w", padx=6, pady=(2, 5)
        )

        self.plot_host = ttk.Frame(frame)
        self.plot_host.grid(row=2, column=0, sticky="nsew")
        self.plot_host.rowconfigure(0, weight=1)
        self.plot_host.columnconfigure(0, weight=1)
        return frame

    def _load_initial_preset(self) -> None:
        if PRESETS:
            first_name = next(iter(PRESETS))
            self.preset_var.set(first_name)
            self._populate_from_problem(PRESETS[first_name])
        else:
            self.preset_var.set(CUSTOM_PRESET)
        self.root.after(120, self.calculate)

    def _on_preset_changed(self, _event: tk.Event | None = None) -> None:
        name = self.preset_var.get()
        if name == CUSTOM_PRESET:
            self.include_origin_var.set(False)
            self.include_infinity_var.set(False)
            self.include_imag_axis_var.set(False)
            self.include_real_axis_var.set(False)
            self.current_reference_note = None
            return
        problem = PRESETS.get(name)
        if problem is not None:
            self._populate_from_problem(problem)

    def _populate_from_problem(self, problem: Any) -> None:
        open_loop = _value(problem, "open_loop")
        self.task_name_var.set(_display(_value(problem, "name", "Nyquist-Aufgabe")))
        if open_loop not in (None, ""):
            self.mode_var.set("direct")
            self.g0_var.set(_display(open_loop))
        else:
            self.mode_var.set("components")
        self.gr_var.set(_display(_value(problem, "controller", "1")))
        self.gs_var.set(_display(_value(problem, "plant", "1")))
        self.gm_var.set(_display(_value(problem, "measurement", "1")))
        self.substitutions_var.set(_format_assignments(_value(problem, "substitutions", {})))
        self.frequencies_var.set(
            _format_frequencies(_value(problem, "support_frequencies", ()))
        )
        gain_symbol = _value(problem, "gain_symbol")
        self.gain_symbol_var.set("" if gain_symbol is None else str(gain_symbol))
        self.positive_gain_var.set(bool(_value(problem, "positive_gain", True)))
        self.plot_gain_var.set(_display(_value(problem, "plot_gain", 1.0)))
        self.include_origin_var.set(bool(_value(problem, "include_origin", True)))
        self.include_infinity_var.set(bool(_value(problem, "include_infinity", True)))
        self.include_imag_axis_var.set(
            bool(_value(problem, "include_imag_axis_crossings", True))
        )
        self.include_real_axis_var.set(
            bool(_value(problem, "include_real_axis_crossings", True))
        )
        self.current_reference_note = _value(problem, "reference_note")
        self._update_mode()

    def _update_mode(self) -> None:
        if self.mode_var.get() == "direct":
            self.components_frame.grid_remove()
            self.direct_frame.grid()
        else:
            self.direct_frame.grid_remove()
            self.components_frame.grid()

    def _build_problem(self) -> Any:
        substitutions = _parse_assignments(self.substitutions_var.get())
        support_frequencies = _parse_frequencies(self.frequencies_var.get())
        try:
            plot_gain = float(self.plot_gain_var.get().strip())
        except ValueError as exc:
            raise ValueError("绘图增益必须是实数。") from exc
        if not math.isfinite(plot_gain):
            raise ValueError("绘图增益必须是有限实数。")

        gain_symbol = self.gain_symbol_var.get().strip() or None
        if gain_symbol and not re.fullmatch(r"[A-Za-z_]\w*", gain_symbol):
            raise ValueError("增益符号无效。示例：K、KR 或 K_P。")

        kwargs = {
            "name": self.task_name_var.get().strip() or "Eigene Nyquist-Aufgabe",
            "open_loop": self.g0_var.get().strip() if self.mode_var.get() == "direct" else None,
            "controller": (
                self.gr_var.get().strip() or "1"
                if self.mode_var.get() == "components"
                else None
            ),
            "plant": (
                self.gs_var.get().strip() or "1"
                if self.mode_var.get() == "components"
                else None
            ),
            "measurement": (
                self.gm_var.get().strip() or "1"
                if self.mode_var.get() == "components"
                else "1"
            ),
            "support_frequencies": support_frequencies,
            "substitutions": substitutions,
            "gain_symbol": gain_symbol,
            "plot_gain": plot_gain,
            "positive_gain": self.positive_gain_var.get(),
            "include_origin": self.include_origin_var.get(),
            "include_infinity": self.include_infinity_var.get(),
            "include_imag_axis_crossings": self.include_imag_axis_var.get(),
            "include_real_axis_crossings": self.include_real_axis_var.get(),
            "reference_note": self.current_reference_note,
        }
        if self.mode_var.get() == "direct" and not kwargs["open_loop"]:
            raise ValueError("请输入开环传递函数 G₀(s)。")
        return ProblemInput(**kwargs)

    def calculate(self) -> None:
        self.calculate_button.state(["disabled"])
        self.export_button.state(["disabled"])
        self.status_var.set("正在计算 / Berechnung läuft …")
        self.root.update_idletasks()
        try:
            problem = self._build_problem()
            result = analyze_problem(problem)
            self.result = result
            self._render_result(result)
        except Exception as exc:
            self.result = None
            self.status_var.set("计算失败。请检查输入。")
            messagebox.showerror("Berechnungsfehler / 计算错误", str(exc), parent=self.root)
        else:
            self.status_var.set("计算完成 / Berechnung abgeschlossen.")
            self.export_button.state(["!disabled"])
            if self.preset_var.get() not in PRESETS:
                self.preset_var.set(CUSTOM_PRESET)
        finally:
            self.calculate_button.state(["!disabled"])

    def _section_map(self, result: Any) -> dict[str, str]:
        method = getattr(result, "section_texts", None)
        if callable(method):
            raw = method()
            if isinstance(raw, Mapping):
                return {str(key): str(value) for key, value in raw.items()}
        return {}

    def _find_section(
        self, sections: Mapping[str, str], keywords: tuple[str, ...], position: int
    ) -> str:
        for key, value in sections.items():
            key_lower = key.casefold()
            if any(keyword.casefold() in key_lower for keyword in keywords):
                return value
        values = list(sections.values())
        return values[position] if position < len(values) else ""

    def _render_result(self, result: Any) -> None:
        sections = self._section_map(result)
        for position, (number, title, keywords) in enumerate(TAB_SPECS):
            content = self._find_section(sections, keywords, position)
            if number in self.text_tabs:
                self.text_tabs[number].set_content(title, content)

        support_text = self._find_section(sections, TAB_SPECS[3][2], 3)
        self.support_summary.set_content(TAB_SPECS[3][1], support_text)
        self._render_exam_tables(result)
        self._render_plot(result)

    def _render_exam_tables(self, result: Any) -> None:
        raw_tables = _value(result, "exam_support_tables", ())
        tables = raw_tables() if callable(raw_tables) else tuple(raw_tables or ())
        by_kind = {_value(table, "kind"): table for table in tables}
        self.real_imag_table.render(by_kind.get("real_imag"))
        self.magnitude_phase_table.render(by_kind.get("magnitude_phase"))

        problem = _value(result, "problem")
        note = _value(problem, "reference_note")
        if note:
            self.support_warning_var.set(f"⚠ Musterlösung 勘误提示：{note}")
            self.support_warning_label.grid()
        else:
            self.support_warning_var.set("")
            self.support_warning_label.grid_remove()

    def _render_plot(self, result: Any) -> None:
        for child in self.plot_host.winfo_children():
            child.destroy()

        omega_raw = _value(result, "plot_omega", ())
        values_raw = _value(result, "plot_values", ())
        omega = np.atleast_1d(
            np.asarray(() if omega_raw is None else omega_raw, dtype=float)
        )
        values = np.atleast_1d(
            np.asarray(() if values_raw is None else values_raw, dtype=np.complex128)
        )
        if omega.size == values.size:
            finite = np.isfinite(omega) & np.isfinite(values.real) & np.isfinite(values.imag)
            omega = omega[finite]
            values = values[finite]
        else:
            omega = np.asarray((), dtype=float)
            values = np.asarray((), dtype=np.complex128)

        if values.size < 2:
            ttk.Label(
                self.plot_host,
                text="没有可绘制的数据。请检查参数是否已数值化。",
                style="Status.TLabel",
            ).grid(row=0, column=0, padx=20, pady=20)
            self.plot_note_var.set("Ortskurve 暂不可用。")
            return

        figure = Figure(figsize=(9.2, 5.7), dpi=100, constrained_layout=True)
        axis = figure.add_subplot(111)
        color_positive = "#245bd6"
        color_negative = "#ef7d32"
        plot_view = self.plot_view_var.get()

        axis.plot(values.real, values.imag, color=color_positive, linewidth=1.8, label="ω: 0 → ∞")
        mirror = np.conjugate(values[::-1])
        if plot_view == "full":
            axis.plot(
                mirror.real,
                mirror.imag,
                color=color_negative,
                linewidth=1.5,
                label="ω: −∞ → 0",
            )
        axis.scatter([-1], [0], marker="x", s=90, linewidths=2.2, color="#d2222d", zorder=5)
        axis.annotate(
            "−1 + j0",
            xy=(-1, 0),
            xytext=(8, 10),
            textcoords="offset points",
            color="#a11620",
        )
        axis.scatter(
            [values.real[0], values.real[-1]],
            [values.imag[0], values.imag[-1]],
            s=30,
            color=[color_positive, "#1e293b"],
            zorder=4,
        )
        self._add_direction_arrow(axis, values, 0.30, color_positive)
        self._add_direction_arrow(axis, values, 0.72, color_positive)
        if plot_view == "full":
            self._add_direction_arrow(axis, mirror, 0.45, color_negative)
        self._mark_axis_crossings(axis, _value(result, "crossings", ()))

        axis.axhline(0, color="#64748b", linewidth=0.9)
        axis.axvline(0, color="#64748b", linewidth=0.9)
        axis.grid(True, color="#d8dee9", linewidth=0.7, alpha=0.8)
        axis.set_xlabel("Re{G0(jω)}")
        axis.set_ylabel("Im{G0(jω)}")
        axis.set_title(
            "Nyquist-Ortskurve – vollständige Kurve / 完整曲线"
            if plot_view == "full"
            else "Nyquist-Ortskurve – Klausuransicht / 考试答案视图"
        )
        axis.set_aspect("equal", adjustable="box")
        axis.legend(loc="best")
        self._set_reasonable_limits(axis, values, include_mirror=plot_view == "full")

        canvas = FigureCanvasTkAgg(figure, master=self.plot_host)
        canvas.draw()
        canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")
        toolbar_frame = ttk.Frame(self.plot_host)
        toolbar_frame.grid(row=1, column=0, sticky="ew")
        toolbar = NavigationToolbar2Tk(canvas, toolbar_frame, pack_toolbar=False)
        toolbar.update()
        toolbar.pack(side="left")

        self.plot_figure = figure
        self.plot_canvas = canvas
        gain_symbol = _value(_value(result, "problem"), "gain_symbol")
        plot_gain = _value(_value(result, "problem"), "plot_gain", 1.0)
        gain_note = (
            f"绘图采用 {gain_symbol} = {_display(plot_gain)}。"
            if gain_symbol
            else "绘图采用当前数值化后的开环传递函数。"
        )
        branch_note = (
            " 当前显示完整正、负频率曲线。"
            if plot_view == "full"
            else " 当前只显示考试答案中的正频率支路。"
        )
        self.plot_note_var.set(
            gain_note + branch_note + " 稳定性始终按完整 Nyquist 曲线判断。"
        )

    def _on_plot_view_changed(self) -> None:
        if self.result is not None:
            self._render_plot(self.result)

    @staticmethod
    def _add_direction_arrow(axis: Any, values: np.ndarray, fraction: float, color: str) -> None:
        if values.size < 6:
            return
        end = max(2, min(values.size - 1, int(values.size * fraction)))
        start = max(0, end - max(1, values.size // 100))
        axis.annotate(
            "",
            xy=(values[end].real, values[end].imag),
            xytext=(values[start].real, values[start].imag),
            arrowprops={"arrowstyle": "->", "color": color, "lw": 1.8},
        )

    @staticmethod
    def _mark_axis_crossings(axis: Any, crossings: Iterable[Any]) -> None:
        for crossing in crossings or ():
            value = _value(crossing, "value")
            if value is None:
                real = _value(crossing, "real")
                imag = _value(crossing, "imag")
                if real is None or imag is None:
                    continue
                try:
                    value = complex(float(real), float(imag))
                except (TypeError, ValueError):
                    continue
            try:
                numeric = complex(value)
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(numeric.real) and math.isfinite(numeric.imag)):
                continue
            axis.scatter(
                [numeric.real], [numeric.imag], s=42, facecolors="white", edgecolors="#111827", zorder=5
            )

    @staticmethod
    def _set_reasonable_limits(
        axis: Any, values: np.ndarray, *, include_mirror: bool
    ) -> None:
        combined_x = np.concatenate((values.real, np.array([-1.0, 0.0])))
        combined_y = (
            np.concatenate((values.imag, -values.imag, np.array([0.0])))
            if include_mirror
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

    def export_html(self) -> None:
        if self.result is None:
            messagebox.showinfo("Noch kein Ergebnis", "请先完成一次计算。", parent=self.root)
            return
        default_name = f"nyquist_report_{datetime.now():%Y%m%d_%H%M%S}.html"
        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="HTML-Bericht speichern / 保存 HTML 报告",
            initialdir=str(APP_DIR),
            initialfile=default_name,
            defaultextension=".html",
            filetypes=(("HTML-Datei", "*.html"), ("Alle Dateien", "*.*")),
        )
        if not selected:
            return
        path = Path(selected)
        try:
            written = write_html_report(
                self.result,
                path,
                plot_view=self.plot_view_var.get(),
            )
        except Exception as exc:
            messagebox.showerror(
                "Exportfehler / 导出错误", f"无法生成报告：\n{exc}", parent=self.root
            )
            return
        final_path = Path(written) if written else path
        messagebox.showinfo(
            "Bericht gespeichert / 已保存",
            f"离线 HTML 报告已保存：\n{final_path}",
            parent=self.root,
        )


def main() -> None:
    root = tk.Tk()
    application = NyquistExamApp(root)
    if os.environ.get("NYQUIST_STARTUP_SMOKE") == "1":
        root.withdraw()
        application.calculate()
        root.update_idletasks()
        if application.result is None:
            root.destroy()
            raise SystemExit(2)
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
