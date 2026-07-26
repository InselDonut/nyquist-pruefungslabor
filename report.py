"""Offline HTML report writer for the Nyquist exam tool.

The report deliberately uses only the Python standard library.  All user and
solver supplied text is HTML-escaped, the stylesheet is embedded in the file,
and an optional PNG plot is embedded as a ``data:`` URL.
"""

from __future__ import annotations

import base64
import binascii
import dataclasses
import html
import io
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any


_MISSING = object()
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

_SECTION_SPECS = (
    (
        "01",
        "Modellierung / 开环建模",
        (
            "01",
            "1",
            "model",
            "modeling",
            "modelling",
            "modellierung",
            "open_loop",
            "openloop",
            "modeling_text",
        ),
    ),
    (
        "02",
        "Real- und Imaginärteil / 实部与虚部",
        (
            "02",
            "2",
            "real_imag",
            "real_imaginary",
            "real_und_imaginarteil",
            "realteil_imaginarteil",
            "real_imag_text",
        ),
    ),
    (
        "03",
        "Betrag und Phase / 幅值与相位",
        (
            "03",
            "3",
            "magnitude_phase",
            "betrag_phase",
            "betrag_und_phase",
            "amplitude_phase",
            "magnitude_phase_text",
        ),
    ),
    (
        "04",
        "Stützstellen / 支撑点",
        (
            "04",
            "4",
            "support",
            "support_points",
            "supportpoints",
            "stutzstellen",
            "stuetzstellen",
            "support_text",
        ),
    ),
    (
        "05",
        "Ortskurve / Nyquist 曲线",
        (
            "05",
            "5",
            "plot",
            "nyquist_plot",
            "nyquistplot",
            "ortskurve",
            "plot_text",
        ),
    ),
    (
        "06",
        "Nyquist-Auswertung / 稳定性",
        (
            "06",
            "6",
            "stability",
            "nyquist_analysis",
            "nyquist_evaluation",
            "auswertung",
            "stability_text",
        ),
    ),
)

_PREFERRED_COLUMNS = (
    "label",
    "omega",
    "omega_exact",
    "omega_numeric",
    "real",
    "real_numeric",
    "imag",
    "imag_numeric",
    "magnitude",
    "magnitude_numeric",
    "phase_deg",
    "value",
)

_COLUMN_LABELS = {
    "label": "Bezeichnung / 名称",
    "omega": "ω",
    "omega_exact": "ω（精确值）",
    "omega_numeric": "ω（数值）",
    "real": "Re{G₀(jω)}",
    "real_numeric": "Re（数值）",
    "imag": "Im{G₀(jω)}",
    "imag_numeric": "Im（数值）",
    "magnitude": "|G₀(jω)|",
    "magnitude_numeric": "|G₀|（数值）",
    "phase_deg": "φ / °",
    "value": "G₀(jω)",
}


def write_html_report(
    result: Any,
    destination: str | Path,
    *,
    plot_view: str = "full",
) -> Path:
    """Write *result* as one self-contained, printable HTML file.

    Parameters
    ----------
    result:
        A solver result object or mapping.  The preferred interface is a
        ``section_texts()`` method returning six named sections.  See the
        module tests for the intentionally permissive compatibility forms.
    destination:
        Target ``.html`` path.  Missing parent directories are created.
    plot_view:
        ``"exam"`` exports only the positive-frequency branch; ``"full"``
        also exports its conjugate negative-frequency branch.

    Returns
    -------
    pathlib.Path
        The path that was written.
    """

    if destination is None:
        raise ValueError("destination darf nicht leer sein / 保存路径不能为空。")
    if plot_view not in {"exam", "full"}:
        raise ValueError("plot_view 必须是 'exam' 或 'full'。")

    output_path = Path(destination).expanduser()
    if output_path.suffix.casefold() not in {".html", ".htm"}:
        output_path = output_path.with_suffix(".html")

    section_values = _collect_section_values(result)
    exam_tables = _collect_exam_tables(result)
    support_rows = _collect_support_rows(result)
    plot_data_uri = _collect_plot_data_uri(result, plot_view)
    problem = _get_value(result, "problem")
    reference_note = _safe_display(_get_value(problem, "reference_note", ""))

    title = _safe_display(_get_value(result, "title", "Nyquist Prüfungsbericht / Nyquist 考试报告"))
    generated_at = _safe_display(
        _get_value(result, "generated_at", datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"))
    )

    cards = []
    for index, (number, section_title, _aliases) in enumerate(_SECTION_SPECS):
        body_parts = [_render_section_value(section_values[index])]
        if number == "04":
            if reference_note:
                body_parts.append(_render_reference_note(reference_note))
            if exam_tables:
                body_parts.append(_render_exam_tables(exam_tables))
            elif support_rows:
                body_parts.append(_render_support_table(result, support_rows))
        if number == "05":
            body_parts.append(_render_plot(plot_data_uri, plot_view))
        cards.append(
            "\n".join(
                (
                    f'<section class="card" id="section-{number}" data-section="{number}">',
                    '  <div class="card-heading">',
                    f'    <span class="section-number">{number}</span>',
                    f"    <h2>{html.escape(section_title)}</h2>",
                    "  </div>",
                    f'  <div class="card-body">{"".join(body_parts)}</div>',
                    "</section>",
                )
            )
        )

    document = _HTML_TEMPLATE.format(
        title=html.escape(title),
        generated_at=html.escape(generated_at),
        cards="\n".join(cards),
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(document, encoding="utf-8", newline="\n")
    return output_path


def _get_value(source: Any, name: str, default: Any = None) -> Any:
    if source is None:
        return default
    if isinstance(source, Mapping):
        return source.get(name, default)
    try:
        return getattr(source, name)
    except (AttributeError, TypeError):
        return default


def _safe_display(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _normalise_key(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(character for character in text if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")


def _collect_section_values(result: Any) -> list[Any]:
    raw_sections = _get_value(result, "section_texts", _MISSING)
    if raw_sections is _MISSING:
        raw_sections = _get_value(result, "sections", _MISSING)
    if callable(raw_sections):
        raw_sections = raw_sections()

    values: list[Any] = [_MISSING] * len(_SECTION_SPECS)
    if isinstance(raw_sections, Mapping):
        normalised = {_normalise_key(key): value for key, value in raw_sections.items()}
        for index, (_number, _title, aliases) in enumerate(_SECTION_SPECS):
            alias_keys = {_normalise_key(alias) for alias in aliases}
            for key, value in normalised.items():
                if key in alias_keys or any(alias in key for alias in alias_keys if len(alias) > 2):
                    values[index] = value
                    break
    elif (
        isinstance(raw_sections, Sequence)
        and not isinstance(raw_sections, (str, bytes, bytearray))
    ):
        for index, value in enumerate(raw_sections[: len(_SECTION_SPECS)]):
            values[index] = value

    for index, (_number, _title, aliases) in enumerate(_SECTION_SPECS):
        if values[index] is not _MISSING:
            continue
        for alias in aliases:
            candidate = _get_value(result, alias, _MISSING)
            if candidate is not _MISSING and not callable(candidate):
                values[index] = candidate
                break

    return [None if value is _MISSING else value for value in values]


def _render_section_value(value: Any) -> str:
    if value is None or value == "":
        return '<p class="empty-note">该步骤没有额外文字结果 / Kein zusätzlicher Text für diesen Schritt.</p>'

    if isinstance(value, Mapping):
        entries = []
        for key, item in value.items():
            entries.append(
                "<div>"
                f"<dt>{html.escape(_safe_display(key))}</dt>"
                f"<dd><pre class=\"formula-text\">{html.escape(_safe_display(item))}</pre></dd>"
                "</div>"
            )
        return f'<dl class="result-list">{"".join(entries)}</dl>'

    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        items = "".join(
            f'<li><pre class="formula-text">{html.escape(_safe_display(item))}</pre></li>'
            for item in value
        )
        return f'<ol class="step-list">{items}</ol>'

    return f'<pre class="formula-text">{html.escape(_safe_display(value))}</pre>'


def _collect_exam_tables(result: Any) -> list[dict[str, Any]]:
    raw_tables = _get_value(result, "exam_support_tables", ())
    if callable(raw_tables):
        raw_tables = raw_tables()
    tables: list[dict[str, Any]] = []
    for raw_table in raw_tables or ():
        headers = tuple(_get_value(raw_table, "headers", ()) or ())
        raw_rows = tuple(_get_value(raw_table, "rows", ()) or ())
        rows: list[tuple[str, tuple[Any, ...]]] = []
        for raw_row in raw_rows:
            if (
                isinstance(raw_row, Sequence)
                and not isinstance(raw_row, (str, bytes, bytearray))
                and len(raw_row) == 2
            ):
                label, values = raw_row
                rows.append((_safe_display(label), tuple(values or ())))
        if headers and rows:
            tables.append(
                {
                    "kind": _safe_display(_get_value(raw_table, "kind", "")),
                    "title": _safe_display(_get_value(raw_table, "title", "")),
                    "headers": headers,
                    "rows": tuple(rows),
                }
            )
    return tables


def _render_reference_note(note: str) -> str:
    return (
        '<aside class="warning-note">'
        "<strong>Musterlösung 勘误提示 / Hinweis:</strong> "
        f"{html.escape(note)}"
        "</aside>"
    )


def _render_exam_tables(tables: list[dict[str, Any]]) -> str:
    rendered: list[str] = []
    for table in tables:
        headers = tuple(table["headers"])
        rows = tuple(table["rows"])
        rendered.append(
            f'<h3 class="exam-table-title">{html.escape(table["title"])}</h3>'
        )
        for start in range(0, len(headers), 8):
            chunk_headers = headers[start : start + 8]
            head = '<th scope="col">ω</th>' + "".join(
                f'<th scope="col">{html.escape(_safe_display(value))}</th>'
                for value in chunk_headers
            )
            body: list[str] = []
            for label, values in rows:
                chunk_values = values[start : start + 8]
                cells = f'<th scope="row">{html.escape(label)}</th>' + "".join(
                    f"<td>{html.escape(_safe_display(value))}</td>"
                    for value in chunk_values
                )
                body.append(f"<tr>{cells}</tr>")
            rendered.append(
                '<div class="table-wrap exam-table-wrap" role="region" '
                'aria-label="Stützstellentabelle" tabindex="0">'
                '<table class="support-table exam-support-table">'
                f"<thead><tr>{head}</tr></thead>"
                f"<tbody>{''.join(body)}</tbody>"
                "</table>"
                "</div>"
            )
    return "".join(rendered)


def _collect_support_rows(result: Any) -> list[dict[str, Any]]:
    raw_rows = _get_value(result, "support_rows", _MISSING)
    if raw_rows is _MISSING:
        raw_rows = _get_value(result, "support_points", ())
    if callable(raw_rows):
        raw_rows = raw_rows()
    if raw_rows is None:
        return []

    if isinstance(raw_rows, Mapping):
        raw_rows = ({"label": key, "value": value} for key, value in raw_rows.items())

    rows: list[dict[str, Any]] = []
    try:
        iterator = iter(raw_rows)
    except TypeError:
        iterator = iter((raw_rows,))

    support_headers = _get_value(result, "support_headers", ())
    for raw_row in iterator:
        row = _row_to_mapping(raw_row, support_headers)
        if row:
            rows.append(row)
    return rows


def _row_to_mapping(raw_row: Any, support_headers: Any) -> dict[str, Any]:
    if isinstance(raw_row, Mapping):
        row = dict(raw_row)
    elif dataclasses.is_dataclass(raw_row) and not isinstance(raw_row, type):
        row = dataclasses.asdict(raw_row)
    elif hasattr(raw_row, "_asdict"):
        row = dict(raw_row._asdict())
    elif isinstance(raw_row, Sequence) and not isinstance(raw_row, (str, bytes, bytearray)):
        headers = list(support_headers or ())
        if len(headers) != len(raw_row):
            headers = [f"column_{index + 1}" for index in range(len(raw_row))]
        row = dict(zip(headers, raw_row))
    else:
        row = {}
        for name in _PREFERRED_COLUMNS:
            value = _get_value(raw_row, name, _MISSING)
            if value is not _MISSING:
                row[name] = value

    value = row.get("value", _MISSING)
    if value is not _MISSING and ("real" not in row or "imag" not in row):
        try:
            numeric = complex(value)
        except (TypeError, ValueError, OverflowError):
            pass
        else:
            row.setdefault("real", numeric.real)
            row.setdefault("imag", numeric.imag)
    return row


def _render_support_table(result: Any, rows: list[dict[str, Any]]) -> str:
    columns = _support_columns(rows)
    configured_headers = _get_value(result, "support_headers", ())
    if isinstance(configured_headers, Mapping):
        header_labels = {str(key): _safe_display(value) for key, value in configured_headers.items()}
    else:
        header_labels = {}

    head = "".join(
        f"<th scope=\"col\">{html.escape(header_labels.get(column, _COLUMN_LABELS.get(column, column)))}</th>"
        for column in columns
    )
    body_rows = []
    for row in rows:
        cells = "".join(
            f"<td>{html.escape(_safe_display(row.get(column, '—')))}</td>" for column in columns
        )
        body_rows.append(f"<tr>{cells}</tr>")

    return (
        '<div class="table-wrap" role="region" aria-label="Stützstellentabelle" tabindex="0">'
        '<table class="support-table">'
        f"<thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table>"
        "</div>"
    )


def _support_columns(rows: list[dict[str, Any]]) -> list[str]:
    present = []
    for row in rows:
        for key in row:
            key_as_text = str(key)
            if key_as_text not in present:
                present.append(key_as_text)
    if "omega_exact" in present and "omega" in present:
        present.remove("omega")
    if "value" in present and ("real" in present or "imag" in present):
        present.remove("value")
    ordered = [column for column in _PREFERRED_COLUMNS if column in present]
    ordered.extend(column for column in present if column not in ordered)
    return ordered


def _collect_plot_data_uri(result: Any, plot_view: str) -> str | None:
    candidate: Any = _MISSING
    for name in ("plot_png", "nyquist_png"):
        candidate = _get_value(result, name, _MISSING)
        if candidate is not _MISSING and candidate is not None:
            break
    if candidate is _MISSING or candidate is None:
        candidate = _get_value(result, "make_plot_png", _MISSING)
    if callable(candidate):
        try:
            candidate = candidate(view=plot_view)
        except TypeError:
            try:
                candidate = candidate()
            except Exception:
                return None
        except Exception:
            return None
    if candidate is _MISSING or candidate is None:
        return None

    if isinstance(candidate, io.BytesIO):
        candidate = candidate.getvalue()
    elif hasattr(candidate, "getvalue") and callable(candidate.getvalue):
        try:
            candidate = candidate.getvalue()
        except Exception:
            return None

    png_bytes: bytes | None = None
    if isinstance(candidate, (bytes, bytearray, memoryview)):
        png_bytes = bytes(candidate)
    elif isinstance(candidate, (str, Path)):
        text = str(candidate)
        if text.startswith("data:image/png;base64,"):
            encoded = text.partition(",")[2]
            try:
                png_bytes = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError):
                return None
        else:
            path = Path(candidate).expanduser()
            if path.is_file():
                try:
                    png_bytes = path.read_bytes()
                except OSError:
                    return None
            else:
                try:
                    png_bytes = base64.b64decode(text, validate=True)
                except (binascii.Error, ValueError):
                    return None

    if not png_bytes or not png_bytes.startswith(_PNG_SIGNATURE):
        return None
    encoded = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _render_plot(data_uri: str | None, plot_view: str) -> str:
    if data_uri is None:
        return (
            '<p class="empty-note plot-note">'
            "当前结果没有可嵌入的 PNG 曲线 / Für dieses Ergebnis ist keine PNG-Ortskurve verfügbar."
            "</p>"
        )
    caption = (
        "Klausuransicht：仅显示正频率支路 ω ≥ 0。"
        if plot_view == "exam"
        else "Vollständige Nyquistkurve：显示正、负频率支路。"
    )
    return (
        '<figure class="nyquist-figure">'
        f'<img src="{data_uri}" alt="Nyquist-Ortskurve / Nyquist 曲线">'
        f"<figcaption>{html.escape(caption)} PNG 已内嵌，可完全离线查看。</figcaption>"
        "</figure>"
    )


_HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'none'; img-src data:; style-src 'unsafe-inline';">
  <title>{title}</title>
  <style>
    :root {{
      color-scheme: light;
      --ink: #172033;
      --muted: #667085;
      --line: #d8dfeb;
      --paper: #ffffff;
      --page: #eef3f9;
      --blue: #245bd6;
      --blue-soft: #eaf0ff;
      --orange: #e87825;
    }}
    * {{ box-sizing: border-box; }}
    html {{ background: var(--page); }}
    body {{
      margin: 0;
      color: var(--ink);
      background: var(--page);
      font-family: "Segoe UI", "Microsoft YaHei UI", "Noto Sans CJK SC", Arial, sans-serif;
      line-height: 1.55;
    }}
    .page {{
      width: min(1120px, calc(100% - 32px));
      margin: 32px auto 56px;
    }}
    .report-header {{
      display: flex;
      justify-content: space-between;
      gap: 24px;
      align-items: flex-end;
      padding: 28px 32px;
      border-top: 5px solid var(--orange);
      border-radius: 14px;
      background: #162a42;
      color: white;
      box-shadow: 0 12px 34px rgba(31, 55, 86, .14);
    }}
    .eyebrow {{
      margin: 0 0 5px;
      color: #a9c1ff;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: .16em;
      text-transform: uppercase;
    }}
    h1 {{ margin: 0; font-size: clamp(25px, 4vw, 38px); line-height: 1.2; }}
    .meta {{ margin: 4px 0 0; color: #cbd5e1; font-size: 13px; text-align: right; }}
    .offline-badge {{
      display: inline-block;
      margin-bottom: 5px;
      padding: 5px 10px;
      border: 1px solid rgba(255,255,255,.26);
      border-radius: 999px;
      font-size: 12px;
      white-space: nowrap;
    }}
    .card {{
      margin-top: 20px;
      overflow: hidden;
      border: 1px solid var(--line);
      border-radius: 13px;
      background: var(--paper);
      box-shadow: 0 7px 22px rgba(31, 55, 86, .07);
    }}
    .card-heading {{
      display: flex;
      align-items: center;
      gap: 13px;
      padding: 16px 20px;
      border-bottom: 1px solid var(--line);
      background: linear-gradient(90deg, var(--blue-soft), #fff 72%);
    }}
    .section-number {{
      display: inline-grid;
      flex: 0 0 38px;
      height: 38px;
      place-items: center;
      border-radius: 9px;
      background: var(--blue);
      color: white;
      font-size: 14px;
      font-weight: 800;
      letter-spacing: .04em;
    }}
    h2 {{ margin: 0; font-size: 20px; }}
    .card-body {{ padding: 20px; }}
    .formula-text {{
      margin: 0;
      padding: 14px 16px;
      overflow-wrap: anywhere;
      white-space: pre-wrap;
      border: 1px solid #e1e7f0;
      border-left: 4px solid var(--blue);
      border-radius: 8px;
      background: #f8fafc;
      color: #111827;
      font: 15px/1.65 "Cascadia Mono", "Consolas", "Microsoft YaHei UI", monospace;
    }}
    .result-list {{ display: grid; gap: 12px; margin: 0; }}
    .result-list > div {{ display: grid; grid-template-columns: minmax(150px, 25%) 1fr; gap: 12px; }}
    .result-list dt {{ padding-top: 12px; font-weight: 700; }}
    .result-list dd {{ margin: 0; }}
    .step-list {{ display: grid; gap: 10px; margin: 0; padding-left: 28px; }}
    .empty-note {{
      margin: 0;
      padding: 12px 14px;
      border: 1px dashed #b7c2d3;
      border-radius: 8px;
      color: var(--muted);
      background: #fbfcfe;
    }}
    .table-wrap {{ margin-top: 16px; overflow-x: auto; }}
    .exam-table-title {{ margin: 20px 0 6px; font-size: 16px; color: #173d73; }}
    .exam-table-wrap {{ margin-top: 6px; }}
    .warning-note {{
      margin: 14px 0;
      padding: 11px 13px;
      border: 1px solid #e2b24b;
      border-left: 5px solid #c68100;
      border-radius: 7px;
      background: #fff8df;
      color: #704700;
    }}
    .support-table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    .support-table th, .support-table td {{
      padding: 10px 12px;
      border: 1px solid var(--line);
      text-align: center;
      white-space: nowrap;
    }}
    .support-table th {{ background: #edf2f9; font-weight: 750; }}
    .exam-support-table tbody th {{ background: #f4f7fb; font-weight: 750; }}
    .support-table tbody tr:nth-child(even) {{ background: #f9fbfd; }}
    .nyquist-figure {{ margin: 18px 0 0; text-align: center; }}
    .nyquist-figure img {{
      display: block;
      width: auto;
      max-width: 100%;
      max-height: 720px;
      margin: 0 auto;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: white;
    }}
    .nyquist-figure figcaption {{ margin-top: 8px; color: var(--muted); font-size: 13px; }}
    .plot-note {{ margin-top: 16px; }}
    .report-footer {{
      margin: 22px 0 0;
      color: var(--muted);
      font-size: 12px;
      text-align: center;
    }}
    @media (max-width: 720px) {{
      .page {{ width: min(100% - 18px, 1120px); margin-top: 9px; }}
      .report-header {{ display: block; padding: 22px; }}
      .meta {{ margin-top: 16px; text-align: left; }}
      .result-list > div {{ grid-template-columns: 1fr; gap: 5px; }}
      .card-body {{ padding: 14px; }}
    }}
    @page {{ size: A4 landscape; margin: 10mm; }}
    @media print {{
      :root {{ --line: #adb5c2; }}
      html, body {{ background: white; }}
      body {{ font-size: 10.5pt; }}
      .page {{ width: 100%; margin: 0; }}
      .report-header {{
        padding: 16px 18px;
        border: 1px solid #6b7280;
        border-top: 4px solid #333;
        border-radius: 0;
        background: white;
        color: black;
        box-shadow: none;
      }}
      .eyebrow, .meta {{ color: #333; }}
      .offline-badge {{ border-color: #777; }}
      .card {{
        margin-top: 12px;
        border-radius: 0;
        box-shadow: none;
        break-inside: avoid;
        page-break-inside: avoid;
      }}
      .card-heading {{ padding: 10px 12px; background: #eef0f3; }}
      .section-number {{ height: 30px; flex-basis: 30px; border-radius: 0; background: #333; }}
      h2 {{ font-size: 14pt; }}
      .card-body {{ padding: 12px; }}
      .formula-text {{ padding: 8px 10px; border-left-color: #333; font-size: 9.5pt; }}
      .support-table {{ font-size: 7.5pt; table-layout: fixed; }}
      .exam-table-title {{ margin: 10px 0 4px; font-size: 10pt; color: black; }}
      .warning-note {{ padding: 6px 8px; border-radius: 0; }}
      .support-table th, .support-table td {{
        padding: 3px 4px;
        white-space: normal;
        overflow-wrap: anywhere;
      }}
      .nyquist-figure img {{ max-height: 165mm; }}
      .report-footer {{ margin-top: 10px; }}
    }}
  </style>
</head>
<body>
  <main class="page">
    <header class="report-header">
      <div>
        <p class="eyebrow">Regelungstechnik · Nyquist-Kriterium</p>
        <h1>{title}</h1>
      </div>
      <div class="meta">
        <span class="offline-badge">Offline · druckbar · 可打印</span><br>
        Erstellt / 生成时间：{generated_at}
      </div>
    </header>
    {cards}
    <p class="report-footer">
      本报告不加载任何外部资源 / Dieser Bericht lädt keine externen Ressourcen.
    </p>
  </main>
</body>
</html>
"""


__all__ = ["write_html_report"]
