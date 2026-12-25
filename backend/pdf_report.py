"""Executive PDF Audit Report generator styled with Corporate/Clean design-system tokens."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fpdf import FPDF

# Design tokens from bergside/awesome-design-skills (corporate + clean)
PALETTE = {
    "header_bg": (15, 23, 42),      # #0F172A Slate 900
    "primary": (59, 130, 246),      # #3B82F6 Blue 500
    "success": (22, 163, 74),       # #16A34A Green 600
    "success_bg": (240, 253, 244),  # #F0FDF4
    "warning": (217, 119, 6),       # #D97706 Amber 600
    "warning_bg": (255, 251, 235),  # #FFFBEB
    "danger": (220, 38, 38),        # #DC2626 Red 600
    "danger_bg": (254, 242, 242),   # #FEF2F2
    "info_bg": (239, 246, 255),     # #EFF6FF
    "surface": (255, 255, 255),     # #FFFFFF
    "surface_muted": (248, 250, 252),  # #F8FAFC
    "border": (226, 232, 240),      # #E2E8F0
    "text": (17, 24, 39),           # #111827
    "text_muted": (75, 85, 99),     # #4B5563
}


def _pdf_safe(text: Any) -> str:
    """Sanitize text for built-in PDF latin-1 fonts and strip inline markdown markers."""
    s = str(text or "")
    s = s.replace("**", "").replace("`", "")
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2022": "*",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00d7": "x",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    return s.encode("latin-1", "replace").decode("latin-1")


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


def _section_heading(pdf: AuditPDF, number: str, title: str) -> None:
    pdf.ln(3)
    y = pdf.get_y()
    if y > pdf.h - 38:
        pdf.add_page()
        y = pdf.get_y()

    # Left accent bar + title
    pdf.set_fill_color(*PALETTE["primary"])
    pdf.rect(pdf.l_margin, y + 1, 2.2, 6, style="F")
    pdf.set_xy(pdf.l_margin + 4.5, y)
    pdf.set_font("Helvetica", "B", 11.5)
    pdf.set_text_color(*PALETTE["text"])
    pdf.cell(0, 8, _pdf_safe(f"{number}. {title}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*PALETTE["border"])
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)


def _status_colors(status_code: str, status_label: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    low = (status_code + " " + status_label).lower()
    if "fail" in low or "error" in low:
        return PALETTE["danger"], PALETTE["danger_bg"]
    if "revised" in low or "caveat" in low:
        return PALETTE["warning"], PALETTE["warning_bg"]
    return PALETTE["success"], PALETTE["success_bg"]


def _format_metric_value(val: Any) -> str:
    if isinstance(val, float):
        if abs(val) >= 1000:
            return f"{val:,.2f}"
        return f"{val:.4f}".rstrip("0").rstrip(".")
    if isinstance(val, int):
        return f"{val:,}"
    if isinstance(val, (dict, list)):
        return _pdf_safe(str(val))[:60]
    return _pdf_safe(val)


def generate_audit_pdf(
    session_id: str,
    query: str,
    profile: dict[str, Any],
    report: dict[str, Any],
) -> bytes:
    """Render an executive-grade PDF audit report using Corporate/Clean design tokens."""
    warnings = profile.get("warnings", []) or []
    traps = report.get("traps_caught", []) or []
    insights = report.get("insight", []) or []
    metrics = report.get("metrics", {}) or {}
    stat_tests = report.get("statistical_tests", []) or []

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

    # Right-aligned Verification Pill inside banner
    pill_w = 56
    pill_x = pdf.w - pdf.r_margin - pill_w
    pdf.set_fill_color(*badge_bg)
    pdf.set_draw_color(*badge_fg)
    pdf.rect(pill_x, 9, pill_w, 11, style="FD")
    pdf.set_xy(pill_x, 11.5)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(*badge_fg)
    pdf.cell(pill_w, 6, _pdf_safe(status_label)[:28], align="C")

    pdf.set_y(36)

    # --- Query & Dataset Summary Card ---
    card_y = pdf.get_y()
    pdf.set_fill_color(*PALETTE["surface_muted"])
    pdf.set_draw_color(*PALETTE["border"])

    # Measure query height by rendering inside padded card
    pdf.set_xy(pdf.l_margin + 4, card_y + 3)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(*PALETTE["text_muted"])
    pdf.cell(0, 5, "AUDIT QUERY", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(pdf.l_margin + 4)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(*PALETTE["text"])
    pdf.multi_cell(usable_w - 8, 5.5, _pdf_safe(query), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # 3-column metadata strip
    col_w = (usable_w - 8) / 3
    meta_y = pdf.get_y()
    meta_items = [
        ("DATASET ROWS", f"{int(profile.get('row_count', 0)):,}"),
        ("COLUMNS", f"{profile.get('col_count', '?')}"),
        ("SESSION ID", session_id),
    ]
    for idx, (label, val) in enumerate(meta_items):
        x = pdf.l_margin + 4 + idx * col_w
        pdf.set_xy(x, meta_y)
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.set_text_color(*PALETTE["text_muted"])
        pdf.cell(col_w, 4, label)
        pdf.set_xy(x, meta_y + 4)
        pdf.set_font("Courier", "B", 9.5)
        pdf.set_text_color(*PALETTE["text"])
        pdf.cell(col_w, 5, _pdf_safe(val))

    card_end_y = meta_y + 12
    pdf.set_draw_color(*PALETTE["border"])
    pdf.rect(pdf.l_margin, card_y, usable_w, card_end_y - card_y, style="D")
    pdf.set_y(card_end_y + 4)

    # --- Section 1: Verified Executive Answer ---
    _section_heading(pdf, "1", "Verified Executive Answer")

    headline = str(report.get("headline", "")).strip()
    if headline:
        h_y = pdf.get_y()
        pdf.set_fill_color(*PALETTE["info_bg"])
        pdf.set_xy(pdf.l_margin + 4, h_y + 2)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(*PALETTE["text"])
        pdf.multi_cell(usable_w - 6, 5.5, _pdf_safe(headline), new_x="LMARGIN", new_y="NEXT")
        h_end = pdf.get_y() + 2
        pdf.set_fill_color(*PALETTE["primary"])
        pdf.rect(pdf.l_margin, h_y, 2.5, h_end - h_y, style="F")
        pdf.set_y(h_end + 3)

    if insights:
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(*PALETTE["text"])
        for item in insights:
            pdf.set_x(pdf.l_margin + 2)
            pdf.multi_cell(
                usable_w - 2,
                5.2,
                _pdf_safe(f"*  {item}"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.ln(1)

    rec_action = str(report.get("recommended_action", "")).strip()
    if rec_action:
        pdf.ln(1.5)
        a_y = pdf.get_y()
        pdf.set_xy(pdf.l_margin + 4, a_y + 2)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*PALETTE["success"])
        pdf.cell(0, 5, "RECOMMENDED ACTION", new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(pdf.l_margin + 4)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(*PALETTE["text"])
        pdf.multi_cell(usable_w - 8, 5.2, _pdf_safe(rec_action), new_x="LMARGIN", new_y="NEXT")
        a_end = pdf.get_y() + 2
        pdf.set_draw_color(*PALETTE["success"])
        pdf.rect(pdf.l_margin, a_y, usable_w, a_end - a_y, style="D")
        pdf.set_fill_color(*PALETTE["success"])
        pdf.rect(pdf.l_margin, a_y, 2.2, a_end - a_y, style="F")
        pdf.set_y(a_end + 2)

    # --- Section 2: Agent 1 - Dataset Health Warnings ---
    _section_heading(pdf, "2", "Agent 1 - Dataset Health Warnings")
    if warnings:
        for w in warnings:
            sev = str(w.get("severity", "info")).lower()
            if sev == "critical":
                bar_col, bg_col = PALETTE["danger"], PALETTE["danger_bg"]
            elif sev == "warning":
                bar_col, bg_col = PALETTE["warning"], PALETTE["warning_bg"]
            else:
                bar_col, bg_col = PALETTE["primary"], PALETTE["info_bg"]

            if pdf.get_y() > pdf.h - 32:
                pdf.add_page()

            w_y = pdf.get_y()
            pdf.set_xy(pdf.l_margin + 4, w_y + 2)
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(*bar_col)
            pdf.multi_cell(
                usable_w - 8,
                4.8,
                _pdf_safe(f"[{sev.upper()}] {w.get('title', '')}"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.set_x(pdf.l_margin + 4)
            pdf.set_font("Helvetica", "", 8.8)
            pdf.set_text_color(*PALETTE["text_muted"])
            pdf.multi_cell(
                usable_w - 8,
                4.6,
                _pdf_safe(w.get("detail", "")),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            w_end = pdf.get_y() + 2
            pdf.set_fill_color(*bar_col)
            pdf.rect(pdf.l_margin, w_y, 2.2, w_end - w_y, style="F")
            pdf.set_draw_color(*PALETTE["border"])
            pdf.rect(pdf.l_margin, w_y, usable_w, w_end - w_y, style="D")
            pdf.set_y(w_end + 2)
    else:
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(*PALETTE["text_muted"])
        pdf.cell(0, 6, "No dataset health warnings flagged.", new_x="LMARGIN", new_y="NEXT")

    # --- Section 3: Agent 3 - Statistical Traps Caught ---
    _section_heading(pdf, "3", "Agent 3 - Statistical & Business-Logic Audit")
    if traps:
        pdf.set_font("Courier", "B", 9.5)
        pdf.set_text_color(*PALETTE["danger"])
        for t in traps:
            pdf.set_x(pdf.l_margin + 2)
            pdf.multi_cell(usable_w - 2, 5.5, _pdf_safe(f"*  {t}"), new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*PALETTE["success"])
        pdf.cell(
            0,
            6,
            "All 6 statistical & business-logic checks passed on first pass (0 traps triggered).",
            new_x="LMARGIN",
            new_y="NEXT",
        )

    # --- Section 4: Key Metrics & Statistical Verification Table ---
    if metrics or stat_tests:
        _section_heading(pdf, "4", "Key Metrics & Statistical Verification")

        if metrics:
            col1_w = usable_w * 0.58
            col2_w = usable_w * 0.42
            # Table Header
            pdf.set_fill_color(*PALETTE["header_bg"])
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(col1_w, 7, "  Metric", border=0, fill=True)
            pdf.cell(col2_w, 7, "Computed Value  ", border=0, fill=True, align="R", new_x="LMARGIN", new_y="NEXT")

            for idx, (k, v) in enumerate(list(metrics.items())[:14]):
                if pdf.get_y() > pdf.h - 22:
                    pdf.add_page()
                bg = PALETTE["surface_muted"] if idx % 2 == 0 else PALETTE["surface"]
                pdf.set_fill_color(*bg)
                pdf.set_draw_color(*PALETTE["border"])
                pdf.set_text_color(*PALETTE["text"])
                pdf.set_font("Helvetica", "", 8.8)
                pdf.cell(col1_w, 6.5, _pdf_safe(f"  {k}")[:55], border="B", fill=True)
                pdf.set_font("Courier", "B", 8.8)
                pdf.cell(
                    col2_w,
                    6.5,
                    _pdf_safe(f"{_format_metric_value(v)}  "),
                    border="B",
                    fill=True,
                    align="R",
                    new_x="LMARGIN",
                    new_y="NEXT",
                )
            pdf.ln(3)

        if stat_tests:
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(*PALETTE["text"])
            pdf.cell(0, 6, "Statistical Tests Executed:", new_x="LMARGIN", new_y="NEXT")
            for st in stat_tests:
                test_name = st.get("test", "Test")
                stat_val = st.get("stat")
                p_val = st.get("p_value")
                note = st.get("note", "")
                p_str = f"{float(p_val):.3e}" if isinstance(p_val, (int, float)) else str(p_val)
                s_str = f"{float(stat_val):.4f}" if isinstance(stat_val, (int, float)) else str(stat_val)
                pdf.set_x(pdf.l_margin + 2)
                pdf.set_font("Helvetica", "", 9)
                pdf.set_text_color(*PALETTE["text_muted"])
                pdf.multi_cell(
                    usable_w - 2,
                    5,
                    _pdf_safe(f"*  {test_name} (stat={s_str}, p={p_str}): {note}"),
                    new_x="LMARGIN",
                    new_y="NEXT",
                )

    return bytes(pdf.output())
