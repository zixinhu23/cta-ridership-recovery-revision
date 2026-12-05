from __future__ import annotations

from pathlib import Path

import pymupdf
from PIL import Image
from reportlab.lib.pagesizes import LEGAL

from artifacts.supplement_code import (
    DATA,
    load_rides,
    recovery_table,
    summarize_recovery,
)

ROOT = Path(__file__).resolve().parents[1]

PDF_PATH = ROOT / "output" / "Zixin_Hu_CTA_Ridership_Recovery_Supplement.pdf"
QA_DIR = ROOT / "output" / "qa"
EXPECTED_WIDTH, EXPECTED_HEIGHT = LEGAL


def expected_text() -> dict[str, str]:
    rides = load_rides(DATA)
    stations = recovery_table(rides)
    summary = summarize_recovery(stations)
    lowest = summary["lowest"]
    highest = summary["highest"]
    line_medians = summary["line_medians"]
    return {
        "count": str(summary["count"]),
        "median": f"{summary['median_recovery']:.1f}%",
        "weighted": f"{summary['weighted_recovery']:.1f}%",
        "lowest": str(lowest.iloc[0]["station"]),
        "highest": str(highest.iloc[0]["station"]),
        "low_line": str(line_medians.index[0]),
        "high_line": str(line_medians.index[-1]),
    }


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    expected = expected_text()
    document = pymupdf.open(PDF_PATH)
    assert document.page_count == 2, f"Expected 2 pages, got {document.page_count}"

    for index, page in enumerate(document, start=1):
        width, height = page.rect.width, page.rect.height
        assert abs(width - EXPECTED_WIDTH) < 1.5, f"Page {index} is not Legal width"
        assert abs(height - EXPECTED_HEIGHT) < 1.5, f"Page {index} is not Legal height"

        text = page.get_text("text")
        assert text.strip(), f"Page {index} has no extractable text"
        assert len(text) > 500, f"Page {index} text seems incomplete"

        blocks = page.get_text("dict")["blocks"]
        text_blocks = [block for block in blocks if block["type"] == 0]
        assert text_blocks, f"Page {index} has no text blocks"

        min_font = 100.0
        max_font = 0.0
        outside = []
        spans = []
        for block in text_blocks:
            for line in block["lines"]:
                for span in line["spans"]:
                    spans.append(span)
                    min_font = min(min_font, span["size"])
                    max_font = max(max_font, span["size"])
                    x0, y0, x1, y1 = span["bbox"]
                    if x0 < 0 or y0 < 0 or x1 > width + 0.5 or y1 > height + 0.5:
                        outside.append((x0, y0, x1, y1, span["text"]))

        assert not outside, f"Page {index} has text outside the page: {outside[:3]}"
        assert min_font >= 6.9, f"Page {index} has {min_font:.2f} pt text"
        code_sizes = [
            span["size"]
            for span in spans
            if span["font"] in ("Courier", "Courier-Oblique")
        ]
        assert code_sizes, f"Page {index} has no code text"
        assert sum(size >= 8.4 for size in code_sizes) >= 20, (
            f"Page {index} does not contain readable 8.5 pt code"
        )
        if index == 2:
            assert min(code_sizes) >= 8.4, f"Page {index} code is only {min(code_sizes):.2f} pt"
        overlaps = []
        for position, first in enumerate(spans):
            x0, y0, x1, y1 = first["bbox"]
            for second in spans[position + 1 :]:
                x2, y2, x3, y3 = second["bbox"]
                if abs(first["origin"][1] - second["origin"][1]) < 0.5:
                    continue
                vertical = min(y1, y3) - max(y0, y2)
                horizontal = min(x1, x3) - max(x0, x2)
                if vertical > 1.5 and horizontal > 8:
                    overlaps.append((first["text"], second["text"]))
        assert not overlaps, f"Page {index} has overlapping text: {overlaps[:3]}"

        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
        image_path = QA_DIR / f"page_{index}.png"
        pixmap.save(image_path)

        with Image.open(image_path) as image:
            sample = image.convert("RGB").resize((360, 510))
            colors = sample.getcolors(maxcolors=200000)
            assert colors is not None and len(colors) > 100, f"Page {index} looks blank"
            pixels = list(sample.get_flattened_data())
            nonwhite = sum(1 for pixel in pixels if min(pixel) < 235)
            coverage = nonwhite / len(pixels)
            assert 0.04 < coverage < 0.8, f"Page {index} coverage looks wrong: {coverage:.2f}"
        print(
            f"page={index} size={width:.1f}x{height:.1f} "
            f"text_blocks={len(text_blocks)} font={min_font:.1f}-{max_font:.1f} "
            f"coverage={coverage:.2f}"
        )

    page_one = document[0].get_text("text")
    page_two = document[1].get_text("text")
    all_text = page_one + "\n" + page_two
    page_one_flat = " ".join(page_one.split())

    assert "comparable: " + expected["count"] in page_one
    assert "def summarize_recovery" in page_one
    assert "station_key=string" in page_one_flat
    assert "entries_2019=Int64" in page_one_flat
    assert "comparable=boolean" in page_one_flat
    assert "cta_station_id" in page_one
    assert "40" in page_one
    assert "Median: " + expected["median"] in page_one
    assert "weighted: " + expected["weighted"] in page_one
    assert "Lowest recovery ratios:" in page_one
    assert expected["lowest"] in page_one
    assert "def format_lowest_rates" in page_two
    assert "def main" in page_two
    assert "Reporting and figure generation" in page_two
    assert "Median " + expected["median"] in page_two
    assert "weighted " + expected["weighted"] in page_two
    assert expected["low_line"] + " Line" in page_two
    assert expected["high_line"] + " Line" in page_two
    assert expected["highest"] in page_two
    assert "lowest recovery ratios" in page_two
    assert "Station recovery by reporting group" in page_two
    assert "Dashed line marks the overall station median" in page_two
    assert "bar colors show values below or above it" in page_two
    assert "estimated underpaid entries" in page_two
    assert "branch-specific adjustment factors" in page_two
    assert "50,000-150,000 thresholds" in page_two
    assert "Western [Forest Park]: comparable" not in all_text
    assert "rank 6/140" not in all_text
    assert "67%" not in all_text
    assert "63%" not in all_text
    assert "66.2%" not in all_text
    assert "66.0%" not in all_text
    assert "five slowest" not in all_text
    assert "docx" not in all_text.lower()
    assert "word" not in all_text.lower()
    print(f"PASS: {PDF_PATH}")


if __name__ == "__main__":
    main()
