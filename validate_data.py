from __future__ import annotations

from pathlib import Path

import pandas as pd

from artifacts.supplement_code import DATA, load_rides, recovery_table, summarize_recovery

ROOT = Path(__file__).resolve().parent


def load_csv(name: str) -> pd.DataFrame:
    path = ROOT / "data" / "processed" / name
    assert path.exists(), f"Missing file: {name}"
    return pd.read_csv(path)


def main() -> None:
    annual_2019 = load_csv("cta_station_entries_2019.csv")
    annual_2025 = load_csv("cta_station_entries_2025.csv")
    rides = load_rides(DATA)

    assert len(annual_2019) == 144, len(annual_2019)
    assert len(annual_2025) == 144, len(annual_2025)
    assert len(rides) == 142, len(rides)
    assert annual_2019["station_key"].nunique() == 144
    assert annual_2025["station_key"].nunique() == 144
    assert rides["station_key"].nunique() == 142
    assert not annual_2019["station_key"].duplicated().any()
    assert not annual_2025["station_key"].duplicated().any()
    assert not rides["station_key"].duplicated().any()

    assert str(rides["line"].dtype) == "category"
    assert str(rides["entries_2019"].dtype) == "Int64"
    assert str(rides["comparable"].dtype) == "boolean"
    assert rides["comparable"].notna().all()

    keys_2019 = set(annual_2019["station_key"])
    keys_2025 = set(annual_2025["station_key"])
    assert keys_2019 - keys_2025 == {"Kildare | Pink"}
    assert keys_2025 - keys_2019 == {"Damen | Green | Lake Street"}
    assert len(keys_2019 & keys_2025) == 143

    assert "Kostner | Pink" in keys_2019
    assert "Kostner | Pink" not in set(rides["station_key"])
    assert rides["entries_2019"].min() >= 100_000

    duplicate_names = rides.groupby(["station", "line"]).size()
    assert duplicate_names[("Harlem", "Blue")] == 2
    assert duplicate_names[("Western", "Blue")] == 2

    assert rides["comparable"].sum() == 140
    stations = recovery_table(rides)
    summary = summarize_recovery(stations)
    expected_recovery = 100 * stations["entries_2025"] / stations["entries_2019"]
    assert expected_recovery.sub(stations["recovery"]).abs().max() < 1e-9
    assert summary["count"] == 140
    assert round(summary["median_recovery"], 1) == 66.1
    assert round(summary["weighted_recovery"], 1) == 65.9

    lowest = summary["lowest"]
    highest = summary["highest"]
    assert lowest["station"].tolist() == [
        "Harlem",
        "Oak Park",
        "Pulaski",
        "Racine",
        "Austin",
    ]
    assert lowest["line"].astype(str).nunique() == 1
    assert lowest["line"].astype(str).iloc[0] == "Blue"
    assert lowest["branch"].astype(str).tolist() == ["Forest Park"] * 5
    assert highest["station"].tolist() == [
        "Morgan",
        "Cermak-Chinatown",
        "Cermak",
    ]

    print("PASS 2019 station totals: 144")
    print("PASS 2025 station totals: 144")
    print("PASS matched station keys: 143")
    print("PASS rows after 2019 base threshold: 142")
    print("PASS comparable stations: 140")
    print(f"PASS median recovery: {summary['median_recovery']:.1f}%")
    print(f"PASS weighted recovery: {summary['weighted_recovery']:.1f}%")
    print("PASS lowest and highest recovery summaries")


if __name__ == "__main__":
    main()
