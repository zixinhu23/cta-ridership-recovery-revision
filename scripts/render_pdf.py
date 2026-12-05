from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import pandas as pd
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import LEGAL
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from artifacts.supplement_code import (
    DATA,
    FIGURE,
    load_rides,
    recovery_table,
    summarize_recovery,
)

ROOT = Path(__file__).resolve().parents[1]

CODE_PATH = ROOT / "artifacts" / "supplement_code.py"
PDF_PATH = ROOT / "output" / "Zixin_Hu_CTA_Ridership_Recovery_Supplement.pdf"
ACCESS_DATE = "2026-12-03"

BLACK = HexColor("#202020")
GREY = HexColor("#666666")
LIGHT_GREY = HexColor("#B8B8B8")
COMMENT = HexColor("#777777")


def compact_lines(lines: list[str]) -> list[str]:
    compact: list[str] = []
    previous_blank = False
    for line in lines:
        blank = not line.strip()
        if blank and previous_blank:
            continue
        compact.append(line.rstrip())
        previous_blank = blank
    while compact and not compact[0].strip():
        compact.pop(0)
    while compact and not compact[-1].strip():
        compact.pop()
    return compact


def split_code() -> tuple[list[str], list[str]]:
    source = CODE_PATH.read_text(encoding="utf-8").splitlines()
    split_at = next(
        index for index, line in enumerate(source)
        if line.startswith("def format_lowest_rates")
    )
    return compact_lines(source[:split_at]), compact_lines(source[split_at:])


def run_analysis() -> list[str]:
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "artifacts.supplement_code"],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
    )
    return [line.rstrip() for line in result.stdout.splitlines() if line.strip()]


def current_summary() -> tuple[pd.DataFrame, dict[str, object]]:
    rides = load_rides(DATA)
    stations = recovery_table(rides)
    return rides, summarize_recovery(stations)


def draw_page_heading(
    pdf: canvas.Canvas,
    title: str,
    subtitle: str,
    page_number: int,
) -> None:
    width, height = LEGAL
    pdf.setFont("Times-Italic", 8.4)
    pdf.setFillColor(GREY)
    pdf.drawString(34, height - 30, "Programming supplement")
    pdf.drawRightString(width - 34, height - 30, "University of Chicago MS-ADS application")

    pdf.setFont("Times-Bold", 18)
    pdf.setFillColor(BLACK)
    pdf.drawString(34, height - 55, title)
    pdf.setFont("Times-Roman", 9.2)
    pdf.setFillColor(GREY)
    pdf.drawString(34, height - 71, subtitle)

    pdf.setStrokeColor(LIGHT_GREY)
    pdf.setLineWidth(0.55)
    pdf.line(34, height - 82, width - 34, height - 82)

    pdf.setFont("Times-Roman", 7.4)
    pdf.setFillColor(BLACK)
    pdf.drawCentredString(width / 2, 24, str(page_number))


def draw_section_title(pdf: canvas.Canvas, title: str, y: float) -> None:
    width, _ = LEGAL
    pdf.setFont("Times-Bold", 9.4)
    pdf.setFillColor(BLACK)
    pdf.drawString(34, y, title)
    pdf.setStrokeColor(LIGHT_GREY)
    pdf.setLineWidth(0.35)
    pdf.line(34, y - 3, width - 34, y - 3)


def draw_code(
    pdf: canvas.Canvas,
    lines: list[str],
    top: float,
    font_size: float = 8.5,
    leading: float = 10.0,
) -> float:
    width, _ = LEGAL
    available = width - 68
    max_chars = max(len(line) for line in lines)
    measured = pdfmetrics.stringWidth("M" * max_chars, "Courier", font_size)
    if measured > available:
        font_size *= available / measured
        leading = font_size * 1.16
    if font_size < 6.7:
        raise ValueError(f"Code would render at {font_size:.2f} pt; shorten the lines.")

    text_object = pdf.beginText(34, top)
    text_object.setLeading(leading)
    for line in lines:
        is_comment = line.lstrip().startswith("#")
        text_object.setFont("Courier-Oblique" if is_comment else "Courier", font_size)
        text_object.setFillColor(COMMENT if is_comment else BLACK)
        text_object.textLine(line)
    pdf.drawText(text_object)
    return top - leading * len(lines)


def draw_account_output(
    pdf: canvas.Canvas,
    lines: list[str],
    top: float,
    font_size: float = 7.6,
    leading: float = 8.4,
) -> float:
    pdf.setFont("Times-Bold", 9.2)
    pdf.setFillColor(BLACK)
    pdf.drawString(34, top, "Output")
    pdf.setStrokeColor(LIGHT_GREY)
    pdf.setLineWidth(0.35)
    pdf.line(34, top - 3, LEGAL[0] - 34, top - 3)

    y = top - 14
    text_object = pdf.beginText(34, y)
    text_object.setFont("Courier", font_size)
    text_object.setFillColor(BLACK)
    text_object.setLeading(leading)
    for line in lines:
        text_object.textLine(line)
    pdf.drawText(text_object)
    return y - leading * len(lines)


def draw_paragraph(
    pdf: canvas.Canvas,
    text: str,
    x: float,
    top: float,
    width: float,
    size: float = 8.7,
    leading: float = 10.7,
) -> float:
    lines = simpleSplit(text, "Times-Roman", size, width)
    pdf.setFont("Times-Roman", size)
    pdf.setFillColor(BLACK)
    y = top
    for line in lines:
        pdf.drawString(x, y, line)
        y -= leading
    return y


def station_phrase(
    frame: pd.DataFrame,
    count: int,
    include_rate: bool = True,
) -> str:
    rows = frame.head(count)
    phrases = []
    for row in rows.itertuples(index=False):
        group = f"{row.line} - {row.branch}" if row.branch else row.line
        if include_rate:
            phrases.append(f"{row.station} ({group}; {row.recovery:.1f}%)")
        else:
            phrases.append(f"{row.station} ({group})")
    if len(phrases) == 1:
        return phrases[0]
    if len(phrases) == 2:
        return f"{phrases[0]} and {phrases[1]}"
    return ", ".join(phrases[:-1]) + ", and " + phrases[-1]


def build_findings(summary: dict[str, object]) -> list[str]:
    line_medians = summary["line_medians"]
    lowest = summary["lowest"]
    highest = summary["highest"]
    lowest_lines = lowest["line"].astype(str)
    same_lowest_line = lowest_lines.nunique() == 1
    low_line = lowest_lines.iloc[0]
    same_lowest_branch = lowest["branch"].astype(str).nunique() == 1
    low_branch = str(lowest["branch"].iloc[0])

    if same_lowest_line and same_lowest_branch:
        low_text = (
            f"The five lowest recovery ratios all belong to the {low_line} Line's "
            f"{low_branch} branch; {station_phrase(lowest, 1)} is the lowest. "
            "The same five remain lowest at 50,000-150,000 thresholds."
        )
    elif same_lowest_line:
        low_text = (
            f"The five lowest recovery ratios all belong to the {low_line} Line. "
            f"{station_phrase(lowest, 1)} is the lowest."
        )
    else:
        low_text = f"The lowest recovery ratio is {station_phrase(lowest, 1)}."

    return [
        (
            f"Across {summary['count']} comparable stations, median recovery was "
            f"{summary['median_recovery']:.1f}%. The entry-weighted recovery was "
            f"{summary['weighted_recovery']:.1f}%."
        ),
        low_text,
        (
            f"Line medians ranged from {line_medians.iloc[0]:.1f}% on the "
            f"{line_medians.index[0]} Line to {line_medians.iloc[-1]:.1f}% on the "
            f"{line_medians.index[-1]} Line. "
            f"{station_phrase(highest, 2, include_rate=False)} exceeded "
            "their 2019 totals."
        ),
    ]


def build_pdf() -> None:
    page_one_code, page_two_code = split_code()
    output_lines = run_analysis()
    _, summary = current_summary()
    findings = build_findings(summary)

    with Image.open(FIGURE) as image:
        image.load()
        if image.width < 1400 or image.height < 600:
            raise ValueError("Chart resolution is too low.")
        colors = image.resize((180, 72)).getcolors(maxcolors=20000)
        if colors is None or len(colors) < 30:
            raise ValueError("Chart appears blank or nearly blank.")

    pdf = canvas.Canvas(str(PDF_PATH), pagesize=LEGAL)
    pdf.setTitle("CTA rail ridership recovery, 2019-2025")
    width, height = LEGAL

    draw_page_heading(
        pdf,
        "CTA rail ridership recovery, 2019-2025",
        (
            f"{summary['count']} comparable stations from CTA annual reports, "
            "with a 100,000-entry 2019 threshold"
        ),
        page_number=1,
    )
    code_top = height - 105
    draw_section_title(pdf, "Loading, typing, and preparing station data", code_top)
    code_bottom = draw_code(pdf, page_one_code, code_top - 14)
    draw_account_output(pdf, output_lines, code_bottom - 20)

    pdf.setStrokeColor(LIGHT_GREY)
    pdf.setLineWidth(0.35)
    pdf.line(34, 68, width - 34, 68)
    pdf.setFont("Times-Roman", 7.5)
    pdf.setFillColor(GREY)
    pdf.drawString(
        34,
        54,
        f"Source: CTA Annual Ridership Reports, CY2019 and CY2025; accessed {ACCESS_DATE}.",
    )
    pdf.drawString(
        34,
        44,
        (
            "Station entries count boardings, not unique riders; "
            f"rates use {summary['count']} comparable stations."
        ),
    )
    pdf.showPage()

    lowest_lines = summary["lowest"]["line"].astype(str)
    if lowest_lines.nunique() == 1:
        page_two_subtitle = (
            f"The five lowest recovery ratios all occur on the {lowest_lines.iloc[0]} Line"
        )
    else:
        page_two_subtitle = "Station recovery varies across CTA report lines"

    draw_page_heading(
        pdf,
        "Station recovery by reporting group",
        page_two_subtitle,
        page_number=2,
    )

    chart_top = height - 100
    chart_width = width - 68
    chart_height = chart_width / 2.85
    pdf.drawImage(
        ImageReader(str(FIGURE)),
        34,
        chart_top - chart_height,
        width=chart_width,
        height=chart_height,
        preserveAspectRatio=True,
        mask="auto",
    )
    pdf.setFont("Times-Italic", 8.0)
    pdf.setFillColor(GREY)
    pdf.drawString(
        34,
        chart_top - chart_height - 10,
        (
            "Figure 1. Dashed line marks the overall station median; bar colors show "
            "values below or above it. "
            f"Median {summary['median_recovery']:.1f}%, "
            f"weighted {summary['weighted_recovery']:.1f}%."
        ),
    )

    code_top = chart_top - chart_height - 29
    draw_section_title(pdf, "Reporting and figure generation", code_top)
    code_bottom = draw_code(pdf, page_two_code, code_top - 14, font_size=8.5, leading=10.0)

    findings_top = code_bottom - 26
    pdf.setFont("Times-Bold", 9.2)
    pdf.setFillColor(BLACK)
    pdf.drawString(34, findings_top, "Findings")
    y = findings_top - 14
    for index, paragraph in enumerate(findings):
        y = draw_paragraph(
            pdf,
            paragraph,
            34,
            y,
            width - 68,
            size=8.4,
            leading=10.0,
        ) - (2 if index < 2 else 0)

    pdf.setStrokeColor(LIGHT_GREY)
    pdf.setLineWidth(0.35)
    pdf.line(34, 68, width - 34, 68)
    pdf.setFont("Times-Roman", 7.5)
    pdf.setFillColor(GREY)
    pdf.drawString(
        34,
        54,
        (
            "2025 entries include estimated underpaid entries; branch-specific adjustment "
            "factors and updated processing"
        ),
    )
    pdf.drawString(
        34,
        44,
        "mean comparisons reflect both ridership and measurement changes.",
    )
    pdf.showPage()

    pdf.save()
    print(PDF_PATH)


if __name__ == "__main__":
    build_pdf()
