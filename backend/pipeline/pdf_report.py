"""Executive PDF Audit Report generator styled with Corporate/Clean design-system tokens."""

from __future__ import annotations

import io
import re
import struct
import unicodedata
from datetime import datetime, timezone
from typing import Any

from fpdf import FPDF

# Design tokens from bergside/awesome-design-skills (corporate + clean)
PALETTE = {
    "header_bg": (15, 23, 42),         # #0F172A Slate 900
    "primary": (37, 99, 235),          # #2563EB Blue 600
    "success": (22, 163, 74),          # #16A34A Green 600
    "success_dark": (21, 128, 61),     # #15803D Green 700
    "success_bg": (240, 253, 244),     # #F0FDF4
    "warning": (217, 119, 6),          # #D97706 Amber 600
    "warning_bg": (255, 251, 235),     # #FFFBEB
    "danger": (220, 38, 38),           # #DC2626 Red 600
    "danger_bg": (254, 242, 242),      # #FEF2F2
    "info_bg": (239, 246, 255),        # #EFF6FF
    "surface": (255, 255, 255),        # #FFFFFF
    "surface_muted": (248, 250, 252),  # #F8FAFC
    "border": (226, 232, 240),         # #E2E8F0
    "text": (17, 24, 39),              # #111827
    "text_muted": (75, 85, 99),        # #4B5563
}

CHART_HEX = ["#2563EB", "#10B981", "#F59E0B", "#8B5CF6", "#DC2626"]


def _pdf_safe(text: Any) -> str:
    """Normalize Unicode to clean ASCII/latin-1 without stray '?' artifacts."""
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = s.replace("**", "").replace("`", "")
    replacements = {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
        "\u207b": "-",
        "\u2022": "*",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00d7": "x",
        "\u2192": "->",
        "\u2190": "<-",
        "\u2248": "~=",
        "\u2264": "<=",
        "\u2265": ">=",
        "\u2260": "!=",
        "\u00b1": "+/-",
        "\u20ac": "EUR ",
        "\u20b9": "INR ",
        "\u00a3": "GBP ",
        "\u200b": "",
        "\u200c": "",
        "\u200d": "",
        "\ufeff": "",
        "\u00a0": " ",
        "\u202f": " ",
        "\u2009": " ",
        "\u200a": " ",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    return s.encode("latin-1", "ignore").decode("latin-1")


def _clean_bullet(text: Any) -> str:
    s = _pdf_safe(text).strip()
    return re.sub(r"^(?:[-*]\s+)+", "", s).strip()


def _clean_action(text: Any) -> str:
    s = _pdf_safe(text).strip()
    s = re.sub(r"\s*(?:Suggested steps|Next steps|Action steps)\s*:\s*$", "", s, flags=re.IGNORECASE)
    if s.endswith(":"):
        s = s[:-1].strip() + "."
    return s


def _ellipsize(pdf: FPDF, text: str, max_w: float) -> str:
    """Truncate text cleanly to fit inside max_w based on active font metrics."""
    s = _pdf_safe(text)
    if max_w <= 4 or pdf.get_string_width(s) <= max_w:
        return s
    ellipsis = "..."
    avail = max_w - pdf.get_string_width(ellipsis)
    if avail <= 0:
        return ellipsis
    while s and pdf.get_string_width(s) > avail:
        s = s[:-1]
    return s.rstrip() + ellipsis


def _measure_lines(pdf: FPDF, width: float, line_h: float, text: str) -> list[str]:
    """Measure exact wrapped lines using fpdf2 dry_run without advancing cursor."""
    if not text:
        return [""]
    lines = pdf.multi_cell(width, line_h, text, align="L", dry_run=True, output="LINES")
    return list(lines) if lines else [text]


class AuditPDF(FPDF):
    """Custom FPDF subclass with corporate header/footer rhythm."""

    def footer(self) -> None:
        self.set_y(-13)
        self.set_draw_color(*PALETTE["border"])
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*PALETTE["text_muted"])
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        self.cell(
            0,
            5,
            f"Autonomous BI Guardrail  |  Generated {ts}  |  Page {self.page_no()}/{{nb}}",
            align="C",
        )


def _ensure_space(pdf: AuditPDF, needed_h: float, bottom_margin: float = 18.0) -> None:
    if pdf.get_y() + needed_h > pdf.h - bottom_margin:
        pdf.add_page()


def _section_heading(pdf: AuditPDF, number: str, title: str) -> None:
    pdf.ln(2.0)
    _ensure_space(pdf, 22)
    y = pdf.get_y()

    pdf.set_fill_color(*PALETTE["primary"])
    pdf.rect(pdf.l_margin, y + 1, 2.2, 6, style="F")
    pdf.set_xy(pdf.l_margin + 4.5, y)
    pdf.set_font("Helvetica", "B", 11.5)
    pdf.set_text_color(*PALETTE["text"])
    pdf.cell(0, 8, _pdf_safe(f"{number}. {title}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*PALETTE["border"])
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(2.2)


def _draw_bullet_row(
    pdf: AuditPDF,
    text: str,
    usable_w: float,
    dot_color: tuple[int, int, int],
    text_color: tuple[int, int, int],
    font_size: float = 9.3,
    line_h: float = 5.0,
) -> None:
    pdf.set_font("Helvetica", "", font_size)
    indent_x = pdf.l_margin + 6.0
    text_w = usable_w - 6.5
    lines = _measure_lines(pdf, text_w, line_h, text)
    needed_h = max(line_h, len(lines) * line_h) + 1.2
    _ensure_space(pdf, needed_h)

    y = pdf.get_y()
    pdf.set_fill_color(*dot_color)
    pdf.ellipse(pdf.l_margin + 2.0, y + (line_h - 1.5) / 2, 1.5, 1.5, style="F")

    pdf.set_xy(indent_x, y)
    pdf.set_text_color(*text_color)
    pdf.multi_cell(text_w, line_h, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1.0)


def _draw_accent_card(
    pdf: AuditPDF,
    usable_w: float,
    bar_color: tuple[int, int, int],
    bg_color: tuple[int, int, int] | None,
    border_color: tuple[int, int, int] | None,
    title: str | None,
    title_color: tuple[int, int, int],
    title_size: float,
    body: str,
    body_color: tuple[int, int, int],
    body_size: float,
    body_bold: bool = False,
) -> None:
    inner_w = usable_w - 9.0
    title_lh = 4.4
    body_lh = 4.6

    title_lines: list[str] = []
    if title:
        pdf.set_font("Helvetica", "B", title_size)
        title_lines = _measure_lines(pdf, inner_w, title_lh, title)
    title_h = (len(title_lines) * title_lh + 0.8) if title else 0.0

    pdf.set_font("Helvetica", "B" if body_bold else "", body_size)
    body_lines = _measure_lines(pdf, inner_w, body_lh, body) if body else []
    body_h = len(body_lines) * body_lh
    card_h = 3.8 + title_h + body_h

    _ensure_space(pdf, card_h + 2)
    top_y = pdf.get_y()

    if bg_color is not None and border_color is not None:
        pdf.set_fill_color(*bg_color)
        pdf.set_draw_color(*border_color)
        pdf.rect(pdf.l_margin, top_y, usable_w, card_h, style="FD")
    elif bg_color is not None:
        pdf.set_fill_color(*bg_color)
        pdf.rect(pdf.l_margin, top_y, usable_w, card_h, style="F")
    elif border_color is not None:
        pdf.set_draw_color(*border_color)
        pdf.rect(pdf.l_margin, top_y, usable_w, card_h, style="D")

    pdf.set_fill_color(*bar_color)
    pdf.rect(pdf.l_margin, top_y, 2.3, card_h, style="F")

    cur_y = top_y + 1.9
    if title:
        pdf.set_xy(pdf.l_margin + 5.0, cur_y)
        pdf.set_font("Helvetica", "B", title_size)
        pdf.set_text_color(*title_color)
        pdf.multi_cell(inner_w, title_lh, title, align="L", new_x="LMARGIN", new_y="NEXT")
        cur_y += title_h

    if body:
        pdf.set_xy(pdf.l_margin + 5.0, cur_y)
        pdf.set_font("Helvetica", "B" if body_bold else "", body_size)
        pdf.set_text_color(*body_color)
        pdf.multi_cell(inner_w, body_lh, body, align="L", new_x="LMARGIN", new_y="NEXT")

    pdf.set_y(top_y + card_h + 1.6)


def _status_colors(status_code: str, status_label: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    low = (status_code + " " + status_label).lower()
    if "fail" in low or "error" in low:
        return PALETTE["danger"], PALETTE["danger_bg"]
    if "out_of_scope" in low or "out of scope" in low:
        return PALETTE["primary"], PALETTE["info_bg"]
    if "revised" in low or "caveat" in low:
        return PALETTE["warning"], PALETTE["warning_bg"]
    return PALETTE["success"], PALETTE["success_bg"]


def _format_metric_value(val: Any) -> str:
    if isinstance(val, bool):
        return "True" if val else "False"
    if isinstance(val, float):
        if abs(val) >= 1000:
            return f"{val:,.2f}"
        return f"{val:.4f}".rstrip("0").rstrip(".") or "0"
    if isinstance(val, int):
        return f"{val:,}"
    if isinstance(val, dict):
        pairs = [f"{k}: {_format_metric_value(v)}" for k, v in list(val.items())[:4]]
        return _pdf_safe(", ".join(pairs))
    if isinstance(val, list):
        items = [_format_metric_value(v) for v in val[:5]]
        return _pdf_safe(", ".join(items))
    return _pdf_safe(val)


def _format_bar_label(val: float) -> str:
    if abs(val) >= 1000:
        return f"{val:,.0f}"
    if abs(val) >= 10:
        return f"{val:.1f}"
    return f"{val:.2f}"


def _png_aspect_ratio(png_bytes: bytes, fallback: float = 3.3 / 7.4) -> float:
    """Read PNG IHDR dimensions directly so frame border matches image aspect ratio."""
    if len(png_bytes) >= 24 and png_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        w_px, h_px = struct.unpack(">II", png_bytes[16:24])
        if w_px > 0 and h_px > 0:
            return h_px / w_px
    return fallback


def _render_chart_png(
    chart_spec: dict[str, Any] | None,
    metrics: dict[str, Any],
) -> tuple[io.BytesIO, float] | None:
    """Render a clean corporate-styled Matplotlib chart PNG and return (buffer, height/width ratio)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    data = (chart_spec or {}).get("data") if isinstance(chart_spec, dict) else None
    if isinstance(data, list) and len(data) > 0:
        first = data[0] if isinstance(data[0], dict) else {}
        keys = list(first.keys())
        if keys:
            x_key = chart_spec.get("x_key")
            if not x_key or x_key not in keys:
                x_key = next((k for k in keys if isinstance(first.get(k), str)), keys[0])
            raw_y = chart_spec.get("y_keys") or []
            y_keys = [k for k in raw_y if k in keys]
            if not y_keys:
                y_keys = [
                    k for k in keys
                    if k != x_key and isinstance(first.get(k), (int, float))
                ][:3]
            if y_keys:
                rows = data[:15]
                x_vals = [_pdf_safe(r.get(x_key, ""))[:18] for r in rows]
                y_labels = chart_spec.get("y_labels") or {}
                chart_type = str(chart_spec.get("type", "bar")).lower()
                title = _pdf_safe(chart_spec.get("title") or "Computed Analytics")

                fig, ax = plt.subplots(figsize=(7.4, 3.3), dpi=180)
                fig.patch.set_facecolor("#FFFFFF")
                ax.set_facecolor("#F8FAFC")

                has_legend = len(y_keys) > 1 or chart_type == "line"

                if chart_type == "line":
                    for idx, yk in enumerate(y_keys):
                        ys = [float(r.get(yk) or 0) for r in rows]
                        ax.plot(
                            x_vals,
                            ys,
                            marker="o",
                            linewidth=2.0,
                            color=CHART_HEX[idx % len(CHART_HEX)],
                            label=_pdf_safe(y_labels.get(yk, yk)),
                        )
                    if len(x_vals) > 5:
                        ax.tick_params(axis="x", rotation=20)
                elif chart_type == "scatter" and len(y_keys) >= 1:
                    xs = [float(r.get(x_key) or 0) for r in rows]
                    ys = [float(r.get(y_keys[0]) or 0) for r in rows]
                    ax.scatter(xs, ys, color=CHART_HEX[0], alpha=0.85, s=44)
                    ax.set_xlabel(_pdf_safe(x_key), fontsize=8.5, color="#4B5563")
                else:
                    n_series = len(y_keys)
                    width = 0.72 / max(1, n_series)
                    x_pos = list(range(len(x_vals)))
                    all_vals = [float(r.get(yk) or 0) for r in rows for yk in y_keys]
                    max_y = max(all_vals, default=1.0)
                    min_y = min(all_vals, default=0.0)
                    span = max(1e-6, max_y - min_y)

                    for idx, yk in enumerate(y_keys):
                        ys = [float(r.get(yk) or 0) for r in rows]
                        offsets = [x + (idx - (n_series - 1) / 2) * width for x in x_pos]
                        bars = ax.bar(
                            offsets,
                            ys,
                            width=width * 0.88,
                            color=CHART_HEX[idx % len(CHART_HEX)],
                            label=_pdf_safe(y_labels.get(yk, yk)),
                            zorder=3,
                        )
                        if len(rows) <= 8 and n_series <= 4:
                            for bar, val in zip(bars, ys):
                                is_neg = val < 0
                                y_text = val - (span * 0.025) if is_neg else val + (span * 0.02)
                                ax.text(
                                    bar.get_x() + bar.get_width() / 2,
                                    y_text,
                                    _format_bar_label(val),
                                    ha="center",
                                    va="top" if is_neg else "bottom",
                                    fontsize=7.2,
                                    fontweight="bold",
                                    color="#1E293B",
                                )
                    y_top = max(0.0, max_y * 1.18) if max_y > 0 else max(0.1, span * 0.15)
                    y_bot = min(0.0, min_y * 1.18) if min_y < 0 else 0.0
                    ax.set_ylim(y_bot, y_top)
                    ax.set_xticks(x_pos)
                    ax.set_xticklabels(
                        x_vals,
                        rotation=20 if len(x_vals) > 5 else 0,
                        ha="right" if len(x_vals) > 5 else "center",
                    )

                title_pad = 24 if has_legend else 10
                ax.set_title(title, fontsize=10.5, fontweight="bold", color="#111827", pad=title_pad)
                ax.tick_params(axis="both", labelsize=8.2, colors="#4B5563")
                ax.grid(axis="y", linestyle="--", linewidth=0.6, color="#CBD5E1", alpha=0.85, zorder=0)
                for spine in ("top", "right"):
                    ax.spines[spine].set_visible(False)
                ax.spines["left"].set_color("#CBD5E1")
                ax.spines["bottom"].set_color("#CBD5E1")
                if has_legend:
                    ax.legend(
                        loc="lower center",
                        bbox_to_anchor=(0.5, 1.01),
                        ncol=min(3, len(y_keys)),
                        frameon=False,
                        fontsize=7.8,
                    )

                plt.tight_layout()
                buf = io.BytesIO()
                fig.savefig(buf, format="png", dpi=180, bbox_inches="tight", pad_inches=0.1)
                plt.close(fig)
                raw = buf.getvalue()
                buf.seek(0)
                return buf, _png_aspect_ratio(raw, 3.3 / 7.4)

    # Fallback: plot numeric scalar metrics when no chart_spec was returned
    num_items = [
        (_pdf_safe(k)[:26], float(v))
        for k, v in (metrics or {}).items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    ][:8]
    if len(num_items) >= 2:
        labels = [item[0] for item in num_items][::-1]
        vals = [item[1] for item in num_items][::-1]
        fig, ax = plt.subplots(figsize=(7.4, 2.9), dpi=180)
        fig.patch.set_facecolor("#FFFFFF")
        ax.set_facecolor("#F8FAFC")
        colors = [CHART_HEX[0] if v >= 0 else CHART_HEX[4] for v in vals]
        bars = ax.barh(labels, vals, color=colors, height=0.55, zorder=3)
        max_abs = max((abs(v) for v in vals), default=1.0) or 1.0
        for bar, val in zip(bars, vals):
            x_off = max_abs * 0.015
            ax.text(
                val + (x_off if val >= 0 else -x_off),
                bar.get_y() + bar.get_height() / 2,
                _format_bar_label(val),
                va="center",
                ha="left" if val >= 0 else "right",
                fontsize=7.5,
                fontweight="bold",
                color="#1E293B",
            )
        ax.set_xlim(min(0.0, min(vals) * 1.18), max(0.0, max(vals) * 1.18) or 1.0)
        ax.set_title("Key Computed Metrics Overview", fontsize=10, fontweight="bold", color="#111827", pad=8)
        ax.tick_params(axis="both", labelsize=8, colors="#4B5563")
        ax.grid(axis="x", linestyle="--", linewidth=0.6, color="#CBD5E1", alpha=0.8, zorder=0)
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        plt.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=180, bbox_inches="tight", pad_inches=0.1)
        plt.close(fig)
        raw = buf.getvalue()
        buf.seek(0)
        return buf, _png_aspect_ratio(raw, 2.9 / 7.4)

    return None


def _draw_check_pills(pdf: AuditPDF, checks: list[str], usable_w: float) -> None:
    """Draw wrapped green check badges cleanly with zero stray wrap separators."""
    _ensure_space(pdf, 16)
    pdf.set_font("Helvetica", "B", 8.2)
    pdf.set_text_color(*PALETTE["text_muted"])
    pdf.cell(0, 5, "Verified Checks:", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1.2)

    pill_h = 5.6
    gap_x = 2.4
    gap_y = 2.0
    cur_x = pdf.l_margin
    cur_y = pdf.get_y()
    max_x = pdf.l_margin + usable_w

    pdf.set_font("Helvetica", "B", 7.4)
    for chk in checks:
        label = _pdf_safe(chk)
        pill_w = min(usable_w, pdf.get_string_width(label) + 6.0)
        if cur_x + pill_w > max_x + 0.01 and cur_x > pdf.l_margin:
            cur_x = pdf.l_margin
            cur_y += pill_h + gap_y
            if cur_y + pill_h > pdf.h - 18:
                pdf.add_page()
                cur_y = pdf.get_y()

        pdf.set_fill_color(*PALETTE["success_bg"])
        pdf.set_draw_color(*PALETTE["success"])
        pdf.rect(cur_x, cur_y, pill_w, pill_h, style="FD")
        pdf.set_xy(cur_x, cur_y + 0.4)
        pdf.set_text_color(*PALETTE["success_dark"])
        pdf.cell(pill_w, pill_h - 0.8, label, align="C")
        cur_x += pill_w + gap_x

    pdf.set_xy(pdf.l_margin, cur_y + pill_h + 2.5)


def _infer_column_specs(
    pdf: AuditPDF,
    cols: list[str],
    rows: list[dict[str, Any]],
    usable_w: float,
) -> tuple[list[float], list[bool], list[int | None]]:
    """Compute proportional column widths, numeric flags, and consistent decimal precision."""
    is_numeric: list[bool] = []
    decimals: list[int | None] = []
    raw_widths: list[float] = []

    pdf.set_font("Helvetica", "B", 8.0)
    header_widths = [pdf.get_string_width(_pdf_safe(c)) + 6.0 for c in cols]

    pdf.set_font("Helvetica", "", 8.4)
    for ci, col_name in enumerate(cols):
        vals = [r.get(col_name) for r in rows if r.get(col_name) is not None and r.get(col_name) != ""]
        num_col = bool(vals) and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals
        )
        is_numeric.append(num_col)

        col_dec: int | None = None
        if num_col:
            has_fraction = any(isinstance(v, float) and not v.is_integer() for v in vals)
            if has_fraction:
                max_abs = max(abs(float(v)) for v in vals)
                col_dec = 2 if max_abs >= 100 else 4
        decimals.append(col_dec)

        max_cell_w = header_widths[ci]
        for r in rows:
            txt = _format_table_cell(r.get(col_name, ""), num_col, col_dec)
            max_cell_w = max(max_cell_w, pdf.get_string_width(txt) + 6.0)
        raw_widths.append(max(14.0, min(max_cell_w, usable_w * 0.52)))

    total_w = sum(raw_widths)
    if total_w <= 0:
        widths = [usable_w / len(cols)] * len(cols)
    else:
        scale = usable_w / total_w
        widths = [w * scale for w in raw_widths]

    return widths, is_numeric, decimals


def _format_table_cell(val: Any, is_numeric: bool, decimals: int | None) -> str:
    if val is None or val == "":
        return "-"
    if is_numeric and isinstance(val, (int, float)) and not isinstance(val, bool):
        if decimals is not None:
            if abs(float(val)) >= 1000:
                return f"{float(val):,.{decimals}f}"
            return f"{float(val):.{decimals}f}"
        return f"{int(val):,}" if isinstance(val, int) or float(val).is_integer() else _format_metric_value(val)
    return _format_metric_value(val)


def generate_audit_pdf(
    session_id: str,
    query: str,
    profile: dict[str, Any],
    report: dict[str, Any],
) -> bytes:
    """Render an executive-grade PDF audit report using Corporate/Clean design tokens."""
    warnings = profile.get("warnings", []) or []
    traps = report.get("traps_caught", []) or []
    checks_passed = report.get("audit_checks_passed", []) or []
    insights = [
        c for item in (report.get("insight", []) or [])
        if (c := _clean_bullet(item)) and not c.endswith(":")
    ]
    metrics = report.get("metrics", {}) or {}
    table_rows = report.get("table", []) or []
    stat_tests = report.get("statistical_tests", []) or []
    chart_spec = report.get("chart_spec")

    status_code = str(report.get("verification_status", ""))
    status_label = str(report.get("status_label", status_code or "Unknown"))
    badge_fg, badge_bg = _status_colors(status_code, status_label)

    pdf = AuditPDF(orientation="P", unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_margins(left=14, top=14, right=14)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    usable_w = pdf.w - pdf.l_margin - pdf.r_margin

    # --- Top Executive Banner ---
    pdf.set_fill_color(*PALETTE["header_bg"])
    pdf.rect(0, 0, pdf.w, 30, style="F")

    pdf.set_xy(pdf.l_margin, 7)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(usable_w * 0.65, 8, "Autonomous BI Guardrail", new_x="LMARGIN", new_y="NEXT")

    pdf.set_xy(pdf.l_margin, 16)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(148, 163, 184)
    pdf.cell(usable_w * 0.65, 6, "Executive Audit & Statistical Verification Report")

    pill_w = 58
    pill_x = pdf.w - pdf.r_margin - pill_w
    pdf.set_fill_color(*badge_bg)
    pdf.set_draw_color(*badge_fg)
    pdf.rect(pill_x, 9, pill_w, 11, style="FD")
    pdf.set_xy(pill_x, 11.5)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(*badge_fg)
    pdf.cell(pill_w, 6, _ellipsize(pdf, status_label, pill_w - 4), align="C")

    pdf.set_y(36)

    # --- Query & Dataset Summary Card ---
    safe_query = _pdf_safe(query)
    pdf.set_font("Helvetica", "B", 10.5)
    query_lines = _measure_lines(pdf, usable_w - 8, 5.4, safe_query)
    card_h = 3.5 + 5.0 + len(query_lines) * 5.4 + 2.5 + 11.5

    card_y = pdf.get_y()
    pdf.set_fill_color(*PALETTE["surface_muted"])
    pdf.set_draw_color(*PALETTE["border"])
    pdf.rect(pdf.l_margin, card_y, usable_w, card_h, style="FD")

    pdf.set_xy(pdf.l_margin + 4, card_y + 3)
    pdf.set_font("Helvetica", "B", 8.2)
    pdf.set_text_color(*PALETTE["text_muted"])
    pdf.cell(usable_w - 8, 5, "AUDIT QUERY", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(pdf.l_margin + 4)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(*PALETTE["text"])
    pdf.multi_cell(usable_w - 8, 5.4, safe_query, new_x="LMARGIN", new_y="NEXT")

    col_w = (usable_w - 8) / 3
    meta_y = card_y + 3.5 + 5.0 + len(query_lines) * 5.4 + 2.0
    meta_items = [
        ("DATASET ROWS", f"{int(profile.get('row_count', 0)):,}"),
        ("COLUMNS", f"{profile.get('col_count', '?')}"),
        ("SESSION ID", session_id),
    ]
    for idx, (label, val) in enumerate(meta_items):
        x = pdf.l_margin + 4 + idx * col_w
        pdf.set_xy(x, meta_y)
        pdf.set_font("Helvetica", "B", 7.3)
        pdf.set_text_color(*PALETTE["text_muted"])
        pdf.cell(col_w, 4, label)
        pdf.set_xy(x, meta_y + 4)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*PALETTE["text"])
        pdf.cell(col_w, 5, _ellipsize(pdf, str(val), col_w - 2))

    pdf.set_y(card_y + card_h + 4)

    is_out_of_scope = status_code == "out_of_scope" or "out of scope" in status_label.lower()

    # --- Section 1: Verified Executive Answer ---
    _section_heading(
        pdf,
        "1",
        "Query Scope Assessment" if is_out_of_scope else "Verified Executive Answer",
    )

    headline = _pdf_safe(str(report.get("headline", "")).strip())
    if headline:
        _draw_accent_card(
            pdf=pdf,
            usable_w=usable_w,
            bar_color=PALETTE["primary"],
            bg_color=PALETTE["info_bg"],
            border_color=None,
            title=None,
            title_color=PALETTE["primary"],
            title_size=8.5,
            body=headline,
            body_color=PALETTE["text"],
            body_size=10.2,
            body_bold=True,
        )

    for item in insights:
        _draw_bullet_row(
            pdf=pdf,
            text=item,
            usable_w=usable_w,
            dot_color=PALETTE["primary"],
            text_color=PALETTE["text"],
            font_size=9.3,
            line_h=5.0,
        )

    rec_action = _clean_action(report.get("recommended_action", ""))
    if rec_action:
        pdf.ln(1.5)
        _draw_accent_card(
            pdf=pdf,
            usable_w=usable_w,
            bar_color=PALETTE["success"],
            bg_color=PALETTE["success_bg"],
            border_color=PALETTE["success"],
            title="RECOMMENDED ACTION",
            title_color=PALETTE["success_dark"],
            title_size=8.6,
            body=rec_action,
            body_color=PALETTE["text"],
            body_size=9.3,
            body_bold=False,
        )

    # --- Section 2: Visual Analytics Chart ---
    chart_result = _render_chart_png(chart_spec, metrics)
    section_num = 2
    if chart_result is not None:
        chart_png, aspect = chart_result
        img_w = usable_w - 2
        img_h = img_w * aspect
        _ensure_space(pdf, img_h + 22)
        _section_heading(pdf, str(section_num), "Visual Analytics")
        img_y = pdf.get_y()
        pdf.set_draw_color(*PALETTE["border"])
        pdf.image(chart_png, x=pdf.l_margin + 1, y=img_y + 1, w=img_w)
        pdf.rect(pdf.l_margin, img_y, usable_w, img_h + 2, style="D")
        pdf.set_y(img_y + img_h + 5)
        section_num += 1

    # --- Section: Agent 1 - Dataset Health Warnings ---
    _section_heading(pdf, str(section_num), "Agent 1 - Dataset Health Warnings")
    section_num += 1
    if is_out_of_scope and warnings:
        pdf.set_font("Helvetica", "", 9.2)
        pdf.set_text_color(*PALETTE["text_muted"])
        pdf.multi_cell(
            usable_w,
            5.0,
            _pdf_safe(
                f"{len(warnings)} dataset health warning(s) were profiled for this file "
                "(omitted in full because the query is outside the dataset's schema)."
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
    elif warnings:
        for w in warnings:
            sev = str(w.get("severity", "info")).lower()
            bar_col = (
                PALETTE["danger"]
                if sev == "critical"
                else PALETTE["warning"]
                if sev == "warning"
                else PALETTE["primary"]
            )
            _draw_accent_card(
                pdf=pdf,
                usable_w=usable_w,
                bar_color=bar_col,
                bg_color=PALETTE["surface"],
                border_color=PALETTE["border"],
                title=_pdf_safe(f"[{sev.upper()}] {w.get('title', '')}"),
                title_color=bar_col,
                title_size=8.8,
                body=_pdf_safe(w.get("detail", "")),
                body_color=PALETTE["text_muted"],
                body_size=8.7,
                body_bold=False,
            )
    else:
        pdf.set_font("Helvetica", "", 9.3)
        pdf.set_text_color(*PALETTE["text_muted"])
        pdf.cell(0, 6, "No dataset health warnings flagged.", new_x="LMARGIN", new_y="NEXT")

    # --- Section: Agent 3 - Statistical Traps Caught ---
    _section_heading(pdf, str(section_num), "Agent 3 - Statistical & Business-Logic Audit")
    section_num += 1
    if traps:
        for t in traps:
            _draw_accent_card(
                pdf=pdf,
                usable_w=usable_w,
                bar_color=PALETTE["danger"],
                bg_color=PALETTE["danger_bg"],
                border_color=PALETTE["danger"],
                title="STATISTICAL TRAP CAUGHT",
                title_color=PALETTE["danger"],
                title_size=8.2,
                body=_pdf_safe(t),
                body_color=PALETTE["text"],
                body_size=9.0,
                body_bold=True,
            )
    elif is_out_of_scope:
        _ensure_space(pdf, 12)
        pdf.set_font("Helvetica", "", 9.3)
        pdf.set_text_color(*PALETTE["text_muted"])
        pdf.cell(
            0,
            6,
            "No quantitative statistical audit executed (query is outside dataset schema/domain).",
            new_x="LMARGIN",
            new_y="NEXT",
        )
    else:
        _ensure_space(pdf, 12)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*PALETTE["success_dark"])
        pdf.cell(
            0,
            6,
            "All 6 statistical & business-logic checks passed on first pass (0 traps triggered).",
            new_x="LMARGIN",
            new_y="NEXT",
        )
    if checks_passed:
        pdf.ln(1.5)
        _draw_check_pills(pdf, [str(c) for c in checks_passed], usable_w)

    # --- Section: Key Metrics, Computed Table & Statistical Verification ---
    if not is_out_of_scope and (metrics or table_rows or stat_tests):
        _section_heading(pdf, str(section_num), "Key Metrics & Statistical Verification")

        if metrics:
            metric_items = list(metrics.items())[:14]
            _ensure_space(pdf, 18)
            col1_w = usable_w * 0.56
            col2_w = usable_w * 0.44
            pdf.set_fill_color(*PALETTE["header_bg"])
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(col1_w, 7, "   Metric", border=0, fill=True)
            pdf.cell(col2_w, 7, "Computed Value   ", border=0, fill=True, align="R", new_x="LMARGIN", new_y="NEXT")

            for idx, (k, v) in enumerate(metric_items):
                _ensure_space(pdf, 8)
                bg = PALETTE["surface_muted"] if idx % 2 == 0 else PALETTE["surface"]
                pdf.set_fill_color(*bg)
                pdf.set_draw_color(*PALETTE["border"])
                pdf.set_text_color(*PALETTE["text"])
                pdf.set_font("Helvetica", "", 8.8)
                pdf.cell(col1_w, 6.6, "   " + _ellipsize(pdf, str(k), col1_w - 6), border="B", fill=True)
                pdf.set_font("Helvetica", "B", 8.8)
                pdf.cell(
                    col2_w,
                    6.6,
                    _ellipsize(pdf, _format_metric_value(v), col2_w - 6) + "   ",
                    border="B",
                    fill=True,
                    align="R",
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
            pdf.ln(4)

        if table_rows and isinstance(table_rows[0], dict):
            t_cols = list(table_rows[0].keys())[:6]
            display_rows = table_rows[:8]
            if t_cols:
                _ensure_space(pdf, 24)
                pdf.set_font("Helvetica", "B", 9.5)
                pdf.set_text_color(*PALETTE["text"])
                pdf.cell(
                    0,
                    6,
                    f"Computed Summary Table (Top {len(display_rows)} Rows)",
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
                pdf.ln(1)

                t_widths, is_num, col_decs = _infer_column_specs(pdf, t_cols, display_rows, usable_w)

                pdf.set_fill_color(*PALETTE["header_bg"])
                pdf.set_text_color(255, 255, 255)
                pdf.set_font("Helvetica", "B", 8.2)
                for ci, col_name in enumerate(t_cols):
                    is_last = ci == len(t_cols) - 1
                    w_c = t_widths[ci]
                    hdr_txt = _ellipsize(pdf, str(col_name), w_c - 5)
                    padded = f"{hdr_txt}  " if is_num[ci] else f"  {hdr_txt}"
                    pdf.cell(
                        w_c,
                        6.8,
                        padded,
                        border=0,
                        fill=True,
                        align="R" if is_num[ci] else "L",
                        new_x="LMARGIN" if is_last else "RIGHT",
                        new_y="NEXT" if is_last else "TOP",
                    )

                for r_idx, row in enumerate(display_rows):
                    _ensure_space(pdf, 8)
                    bg = PALETTE["surface_muted"] if r_idx % 2 == 0 else PALETTE["surface"]
                    pdf.set_fill_color(*bg)
                    pdf.set_draw_color(*PALETTE["border"])
                    pdf.set_text_color(*PALETTE["text"])
                    pdf.set_font("Helvetica", "", 8.6)
                    for ci, col_name in enumerate(t_cols):
                        is_last = ci == len(t_cols) - 1
                        w_c = t_widths[ci]
                        raw_txt = _format_table_cell(row.get(col_name, ""), is_num[ci], col_decs[ci])
                        cell_txt = _ellipsize(pdf, raw_txt, w_c - 5)
                        padded = f"{cell_txt}  " if is_num[ci] else f"  {cell_txt}"
                        pdf.cell(
                            w_c,
                            6.4,
                            padded,
                            border="B",
                            fill=True,
                            align="R" if is_num[ci] else "L",
                            new_x="LMARGIN" if is_last else "RIGHT",
                            new_y="NEXT" if is_last else "TOP",
                        )
                pdf.ln(4)

        if stat_tests:
            _ensure_space(pdf, 16)
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(*PALETTE["text"])
            pdf.cell(0, 6, "Statistical Tests Executed", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
            for st in stat_tests:
                test_name = st.get("test", "Test")
                stat_val = st.get("stat")
                p_val = st.get("p_value")
                note = st.get("note", "")
                p_str = f"{float(p_val):.3e}" if isinstance(p_val, (int, float)) else str(p_val)
                s_str = f"{float(stat_val):.4f}" if isinstance(stat_val, (int, float)) else str(stat_val)
                _draw_bullet_row(
                    pdf=pdf,
                    text=_pdf_safe(f"{test_name} (stat={s_str}, p={p_str}): {note}"),
                    usable_w=usable_w,
                    dot_color=PALETTE["primary"],
                    text_color=PALETTE["text_muted"],
                    font_size=8.9,
                    line_h=4.8,
                )

    return bytes(pdf.output())
