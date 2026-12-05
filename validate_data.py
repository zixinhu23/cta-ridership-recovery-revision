from __future__ import annotations

import json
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
    assert annual_2019["cta_station_id"].notna().sum() == 143
    assert annual_2019.loc[
        annual_2019["cta_station_id"].isna(), "station_key"
    ].tolist() == ["Kildare | Pink"]
    assert annual_2025["cta_station_id"].notna().sum() == 144
    assert rides["cta_station_id"].notna().all()
    assert rides["cta_station_id"].nunique() == 142

    assert str(rides["line"].dtype) == "category"
    assert str(rides["cta_station_id"].dtype) == "string"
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
    lookups = rides.set_index("station_key")["cta_station_id"]
    assert lookups["Harlem | Blue | Forest Park"] == "40980"
    assert lookups["Western | Blue | Forest Park"] == "40220"
    assert lookups["Western | Blue | O'Hare"] == "40670"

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

    audit_path = ROOT / "data" / "processed" / "cta_pipeline_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    assert audit["annual_sections"] == {"2019": 144, "2025": 144}
    assert audit["annual_sections_with_station_id"] == {"2019": 143, "2025": 144}
    assert audit["matched_station_keys"] == 143
    assert audit["after_2019_base_threshold"] == 142
    assert audit["comparable"] == 140
    western = audit["spot_checks"][0]
    assert western["station_key"] == "Western | Blue | Forest Park"
    assert western["cta_station_id"] == "40220"
    assert western["comparable"] is True
    assert round(western["recovery_pct"], 1) == 38.9
    assert western["rank"] == 6
    assert western["in_lowest_five"] is False
    live_western = stations[stations["station_key"].eq(western["station_key"])].iloc[0]
    live_rank = int(stations.index[stations["station_key"].eq(western["station_key"])][0]) + 1
    assert live_rank == western["rank"]
    assert abs(float(live_western["recovery"]) - western["recovery_pct"]) < 1e-12
    assert [row["station_key"] for row in audit["excluded"]] == [
        "Berwyn | Red | North Side",
        "Lawrence | Red | North Side",
    ]

    non_comparable = set(rides.loc[~rides["comparable"], "station_key"])
    full = annual_2019[["station_key", "entries_2019"]].merge(
        annual_2025[["station_key", "entries_2025"]],
        on="station_key",
    )
    full["recovery"] = 100 * full["entries_2025"] / full["entries_2019"]
    for threshold in (50_000, 75_000, 100_000, 125_000, 150_000):
        sample = full[
            (full["entries_2019"] >= threshold)
            & ~full["station_key"].isin(non_comparable)
        ]
        assert sample.nsmallest(5, "recovery")["station_key"].tolist() == [
            "Harlem | Blue | Forest Park",
            "Oak Park | Blue | Forest Park",
            "Pulaski | Blue | Forest Park",
            "Racine | Blue | Forest Park",
            "Austin | Blue | Forest Park",
        ]

    print("PASS 2019 station totals: 144")
    print("PASS 2025 station totals: 144")
    print("PASS current CTA station IDs: 143 (2019) / 144 (2025)")
    print("PASS matched station keys: 143")
    print("PASS rows after 2019 base threshold: 142")
    print("PASS comparable stations: 140")
    print("PASS Western (Forest Park Blue): comparable, rank 6/140")
    print(f"PASS median recovery: {summary['median_recovery']:.1f}%")
    print(f"PASS weighted recovery: {summary['weighted_recovery']:.1f}%")
    print("PASS 50k-150k thresholds preserve the five lowest stations")
    print("PASS lowest and highest recovery summaries")


if __name__ == "__main__":
    main()
