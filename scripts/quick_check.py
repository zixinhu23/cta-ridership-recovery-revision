from __future__ import annotations

from pathlib import Path

import pymupdf
from reportlab.lib.pagesizes import LEGAL

from artifacts.supplement_code import DATA, load_rides, recovery_table, summarize_recovery

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "output" / "Zixin_Hu_CTA_Ridership_Recovery_Supplement.pdf"
EXPECTED_WIDTH, EXPECTED_HEIGHT = LEGAL


def main() -> None:
    rides = load_rides(DATA)
    stations = recovery_table(rides)
    summary = summarize_recovery(stations)

    assert summary["count"] == 140
    assert round(summary["median_recovery"], 1) == 66.1
    assert round(summary["weighted_recovery"], 1) == 65.9
    assert summary["lowest"]["station"].tolist() == [
        "Harlem",
        "Oak Park",
        "Pulaski",
        "Racine",
        "Austin",
    ]

    document = pymupdf.open(PDF)
    assert document.page_count == 2
    for page in document:
        assert abs(page.rect.width - EXPECTED_WIDTH) < 1.5
        assert abs(page.rect.height - EXPECTED_HEIGHT) < 1.5

    text = "\n".join(page.get_text("text") for page in document)
    assert "Reports: 144 + 144 sections; matched: 143" in text
    assert "After 100k threshold: 142; comparable: 140" in text
    assert "Median: 66.1%; weighted: 65.9%" in text
    assert "github.com/zixinhu23/cta-ridership-recovery-revision" in text
    assert "Harlem [Forest Park]" in text
    assert "Western [Forest Park]: comparable" not in text
    assert "Berwyn [40340]" in text
    assert "Lawrence [40770]" in text
    assert "estimated underpaid entries" in text
    assert "branch-specific adjustment factors" in text
    assert "50,000-150,000 thresholds" in text
    assert "Dashed line marks the overall station median" in text
    assert "66.2%" not in text
    assert "66.0%" not in text

    print("QUICK CHECK: PASS")
    print("PDF pages: 2")
    print("Comparable stations: 140")
    print("Median / weighted: 66.1% / 65.9%")


if __name__ == "__main__":
    main()
