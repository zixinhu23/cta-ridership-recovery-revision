from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re

import pandas as pd
import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REFERENCE = ROOT / "data" / "reference" / "cta_station_ids.csv"
PROCESSED = ROOT / "data" / "processed"

GENERIC_LABELS = {
    "Average",
    "Weekday",
    "Saturday",
    "Sunday",
    "Annual",
    "Total",
    "Entries",
    "Rides",
    "Last",
    "Yr",
    "Cur",
    "%",
    "Chg",
    "Note:",
    "Route",
    "Page",
    "Calendar",
    "Year",
    "indicates",
    "station/entrance",
    "is",
    "accessible",
}

NON_COMPARABLE_REASONS = {
    "Berwyn": "Reopened July 20, 2025; partial-year 2025 entries.",
    "Lawrence": "Reopened July 20, 2025; partial-year 2025 entries.",
}
REPORTS = {
    2019: (RAW / "2019_Annual_Ridership_Report.pdf", 12),
    2025: (RAW / "2025_Annual_Ridership_Report.pdf", 14),
}


def group_rows(page: pdfplumber.page.Page) -> list[list[dict]]:
    words = page.extract_words(
        x_tolerance=2,
        y_tolerance=2,
        keep_blank_chars=False,
        use_text_flow=True,
    )
    grouped: dict[float, list[dict]] = defaultdict(list)
    for word in words:
        grouped[round(word["top"] / 3) * 3].append(word)
    return [sorted(grouped[top], key=lambda word: word["x0"]) for top in sorted(grouped)]


def numeric_columns(words: list[dict]) -> tuple[int | None, int | None]:
    previous = None
    current = None

    for word in words:
        token = word["text"].replace(",", "")
        if "%" in token or not re.fullmatch(r"-?\d+(?:\.\d+)?", token):
            continue
        value = int(float(token))
        if 580 <= word["x0"] < 628:
            previous = value
        elif 628 <= word["x0"] < 662:
            current = value

    return previous, current


def normalize_line(line: str) -> str:
    lowered = line.lower()
    for color in ("red", "blue", "brown", "green", "orange", "pink", "purple", "yellow"):
        if color in lowered:
            return color.title()
    if "loop" in lowered:
        return "Loop"
    return line.strip()


def split_line_header(text: str) -> tuple[str, str]:
    line = normalize_line(text)
    branch = ""
    if " - " in text:
        branch = text.split(" - ", 1)[1].strip()
    return line, branch


def station_key(station: str, line: str, branch: str) -> str:
    return " | ".join(part for part in (station, line, branch) if part)


def canonical_station_name(name: str) -> str:
    line_suffix = re.compile(r"\s+(?:(?:Red|Blue|Brown|Green|Orange|Pink|Purple|Yellow),?\s*)+$")
    name = line_suffix.sub("", name)
    name = re.sub(r"\s+\(Main Entrance\)$", "", name, flags=re.IGNORECASE)
    return name.strip(" ,")


def extract_year(pdf_path: Path, first_page: int) -> pd.DataFrame:
    records: list[dict] = []
    station: str | None = None
    current_line = ""
    current_branch = ""
    pending_station_total = False

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages[first_page - 1 :]:
            for words in group_rows(page):
                labels = [word for word in words if word["x0"] < 230]
                label_text = " ".join(word["text"] for word in labels)
                station_start = [word for word in words if 95 <= word["x0"] < 112]
                station_words = list(station_start)
                if station_start:
                    station_words.extend(word for word in words if 112 <= word["x0"] < 190)
                station_text = " ".join(word["text"] for word in station_words)
                x85_text = " ".join(word["text"] for word in words if 70 <= word["x0"] < 90)
                data = [word for word in words if word["x0"] >= 270]
                previous, current = numeric_columns(words) if data else (None, None)

                if not data:
                    if label_text.startswith("Station Total"):
                        pending_station_total = True
                        continue
                    if "Line" in label_text and "Total" not in label_text:
                        if x85_text:
                            new_line, explicit_branch = split_line_header(label_text)
                            if new_line != current_line or explicit_branch:
                                current_branch = explicit_branch
                            current_line = new_line
                        continue
                    if label_text == "Loop":
                        current_line = "Loop"
                        current_branch = ""
                        continue
                    if (
                        station_text
                        and "Line" not in station_text
                        and "Total" not in station_text
                        and not any(token in GENERIC_LABELS for token in station_text.split())
                    ):
                        station = canonical_station_name(station_text)
                    continue

                if label_text.startswith("Station Total") or pending_station_total:
                    if station and current is not None:
                        records.append(
                            {
                                "station": station,
                                "line": current_line,
                                "branch": current_branch,
                                "entries_previous_year": previous,
                                "entries_current_year": current,
                            }
                        )
                    pending_station_total = False
                    continue

                if (
                    station_text
                    and "Line" not in station_text
                    and "Total" not in station_text
                    and not any(token in GENERIC_LABELS for token in station_text.split())
                ):
                    station = canonical_station_name(station_text)
                    if current is not None:
                        records.append(
                            {
                                "station": station,
                                "line": current_line,
                                "branch": current_branch,
                                "entries_previous_year": previous,
                                "entries_current_year": current,
                            }
                        )

    frame = pd.DataFrame(records).dropna(subset=["entries_current_year"])
    frame = frame.groupby(["station", "line", "branch"], as_index=False).max()
    frame.insert(
        0,
        "station_key",
        [
            station_key(station_name, line, branch)
            for station_name, line, branch in frame[["station", "line", "branch"]].itertuples(
                index=False,
                name=None,
            )
        ],
    )
    if frame["station_key"].duplicated().any():
        raise ValueError("station_key must be unique within each annual report.")
    return frame


def build_annual_frames() -> dict[int, pd.DataFrame]:
    station_ids = pd.read_csv(
        REFERENCE,
        dtype="string",
        keep_default_na=False,
    )
    if station_ids["station_key"].duplicated().any():
        raise ValueError("station_id lookup must contain one row per station_key.")

    frames = {}
    for year, (path, first_page) in REPORTS.items():
        frame = extract_year(path, first_page)
        frame = frame.rename(
            columns={
                "entries_previous_year": f"entries_{year - 1}",
                "entries_current_year": f"entries_{year}",
            }
        )
        frame = frame.merge(
            station_ids,
            on="station_key",
            how="left",
            validate="one_to_one",
        )
        if frame["cta_station_id"].isna().any():
            raise ValueError("Every extracted station must have a station_id mapping.")
        missing_ids = set(frame.loc[frame["cta_station_id"].eq(""), "station_key"])
        allowed_missing = {"Kildare | Pink"} if year == 2019 else set()
        if missing_ids != allowed_missing:
            raise ValueError(f"Unexpected missing station IDs: {sorted(missing_ids)}")
        frame = frame[
            [
                "station_key",
                "cta_station_id",
                "id_source",
                "station",
                "line",
                "branch",
                f"entries_{year - 1}",
                f"entries_{year}",
            ]
        ]
        frames[year] = frame
    return frames


def build_recovery_table(frames: dict[int, pd.DataFrame]) -> pd.DataFrame:
    combined = frames[2019].merge(
        frames[2025][["station_key", "entries_2025"]],
        on="station_key",
        how="inner",
    )
    combined["recovery_pct"] = combined["entries_2025"] / combined["entries_2019"] * 100
    combined = combined[combined["entries_2019"] >= 100_000].copy()
    combined["analysis_note"] = combined["station"].map(NON_COMPARABLE_REASONS).fillna("")
    combined["comparable"] = combined["analysis_note"].eq("")
    combined.sort_values("recovery_pct", inplace=True)
    return combined[
        [
            "station",
            "station_key",
            "cta_station_id",
            "line",
            "branch",
            "entries_2019",
            "entries_2025",
            "recovery_pct",
            "comparable",
            "analysis_note",
        ]
    ]


def build_audit(frames: dict[int, pd.DataFrame], recovery: pd.DataFrame) -> dict:
    matched = set(frames[2019]["station_key"]) & set(frames[2025]["station_key"])
    comparable = recovery[recovery["comparable"]].sort_values(
        ["recovery_pct", "station_key"]
    ).reset_index(drop=True)
    western_key = "Western | Blue | Forest Park"
    western_rows = comparable[comparable["station_key"].eq(western_key)]
    if len(western_rows) != 1:
        raise ValueError("Western (Forest Park Blue) must appear once in the comparison.")
    western = western_rows.iloc[0]
    western_rank = int(western_rows.index[0]) + 1
    audit = {
        "annual_sections": {str(year): len(frame) for year, frame in frames.items()},
        "annual_sections_with_station_id": {
            str(year): int(frame["cta_station_id"].ne("").sum())
            for year, frame in frames.items()
        },
        "matched_station_keys": len(matched),
        "after_2019_base_threshold": len(recovery),
        "comparable": int(recovery["comparable"].sum()),
        "spot_checks": [
            {
                "station_key": western_key,
                "display_name": "Western [Forest Park]",
                "cta_station_id": western["cta_station_id"],
                "comparable": True,
                "recovery_pct": float(western["recovery_pct"]),
                "rank": western_rank,
                "in_lowest_five": western_rank <= 5,
            }
        ],
        "excluded": [
            {
                "station_key": row.station_key,
                "cta_station_id": row.cta_station_id,
                "recovery_pct": float(row.recovery_pct),
                "reason": row.analysis_note,
            }
            for row in recovery.loc[~recovery["comparable"]].itertuples(index=False)
        ],
    }
    return audit


def write_audit(frames: dict[int, pd.DataFrame], recovery: pd.DataFrame) -> None:
    audit = build_audit(frames, recovery)
    path = PROCESSED / "cta_pipeline_audit.json"
    path.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    frames = build_annual_frames()
    for year, frame in frames.items():
        with_id = int(frame["cta_station_id"].ne("").sum())
        print(f"{year}: {len(frame)} station sections; {with_id} with CTA station IDs")
        frame.to_csv(
            PROCESSED / f"cta_station_entries_{year}.csv",
            index=False,
        )

    combined = build_recovery_table(frames)
    matched = set(frames[2019]["station_key"]) & set(frames[2025]["station_key"])
    print(f"Matched station keys: {len(matched)}")
    print(f"Rows after 2019 base threshold: {len(combined)}")
    print(f"Comparable stations: {int(combined['comparable'].sum())}")
    print("Not comparable:")
    print(
        combined.loc[
            ~combined["comparable"],
            ["station", "cta_station_id", "recovery_pct", "analysis_note"],
        ].to_string(index=False)
    )
    output = PROCESSED / "cta_station_recovery.csv"
    combined.to_csv(output, index=False)
    write_audit(frames, combined)
    print(f"Wrote {len(combined)} stations after the 2019 base threshold to {output}")
    print(combined.head(12).to_string(index=False))
    print(combined.tail(12).to_string(index=False))


if __name__ == "__main__":
    main()
