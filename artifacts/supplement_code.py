# https://github.com/zixinhu23/cta-ridership-recovery-revision
# ETL maps report sections to CTA station IDs; station_key keeps line and branch.
import json
from pathlib import Path

import pandas as pd

from scripts.recovery_plot import draw_recovery

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "cta_station_recovery.csv"
AUDIT = DATA.parent / "cta_pipeline_audit.json"
FIGURE = ROOT / "output" / "figures" / "cta_recovery.png"

DTYPES = {
    "station_key": "string", "cta_station_id": "string",
    "station": "string", "line": "string", "branch": "string",
    "entries_2019": "Int64", "entries_2025": "Int64",
    "recovery_pct": "float64", "comparable": "boolean",
    "analysis_note": "string",
}


def load_rides(path: str | Path) -> pd.DataFrame:
    rides = pd.read_csv(path, dtype=DTYPES)
    missing = set(DTYPES).difference(rides.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    if rides["station_key"].duplicated().any():
        raise ValueError("station_key must uniquely identify each station.")
    if rides["cta_station_id"].isna().any():
        raise ValueError("Every analyzed station must have a CTA station ID.")
    rides["station"] = rides["station"].str.strip()
    rides["line"] = rides["line"].astype("category")
    rides["branch"] = rides["branch"].fillna("").str.strip()
    rides.attrs["audit"] = json.loads(AUDIT.read_text(encoding="utf-8"))
    return rides


def recovery_table(rides: pd.DataFrame, min_base: int = 100_000) -> pd.DataFrame:
    usable = rides.dropna(
        subset=["station_key", "station", "line", "entries_2019", "entries_2025"]
    ).copy()
    usable = usable[usable["comparable"].fillna(False)]
    # Small stations make percentage swings noisy; 50k-150k keeps the same lowest five.
    usable = usable[(usable["entries_2019"] >= min_base) & (usable["entries_2025"] > 0)]
    usable["recovery"] = 100 * usable["entries_2025"] / usable["entries_2019"]
    return usable.sort_values("recovery").reset_index(drop=True)


def summarize_recovery(stations: pd.DataFrame) -> dict[str, object]:
    """Collect the values used by the console, chart, and PDF."""
    weighted = 100 * stations["entries_2025"].sum() / stations["entries_2019"].sum()
    return {
        "stations": stations, "count": len(stations),
        "median_recovery": float(stations["recovery"].median()),
        "weighted_recovery": float(weighted),
        "lowest": stations.nsmallest(5, "recovery"),
        "highest": stations.nlargest(3, "recovery"),
        "line_medians": stations.groupby("line", observed=True)["recovery"].median().sort_values(),
    }


def format_lowest_rates(frame: pd.DataFrame) -> str:
    view = frame[["station", "branch", "recovery"]].copy()
    branch = view["branch"].fillna("")
    view["station"] = view["station"].where(branch.eq(""), view["station"] + " [" + branch + "]")
    parts = [
        f"{station} {recovery:.1f}%"
        for station, recovery in view[["station", "recovery"]].itertuples(index=False, name=None)
    ]
    return "\n".join(("; ".join(parts[:3]), "; ".join(parts[3:])))


def main() -> None:
    rides = load_rides(DATA)
    stations = recovery_table(rides)
    summary = summarize_recovery(stations)
    audit = rides.attrs["audit"]

    print(f"Reports: {audit['annual_sections']['2019']} + "
          f"{audit['annual_sections']['2025']} sections; "
          f"matched: {audit['matched_station_keys']}")
    print(f"After 100k threshold: {audit['after_2019_base_threshold']}; "
          f"comparable: {audit['comparable']}")
    for row in audit["excluded"]:
        station = row["station_key"].split(" | ")[0]
        print(f"Excluded: {station} [{row['cta_station_id']}] - {row['reason']}")
    western = audit["spot_checks"][0]
    print(f"{western['display_name']}: comparable; {western['recovery_pct']:.1f}%; "
          f"rank {western['rank']}/{audit['comparable']}.")
    types = rides[["station_key", "entries_2019", "comparable"]].dtypes
    print("Types:", ", ".join(f"{column}={dtype}" for column, dtype in types.items()))
    print(f"Median: {summary['median_recovery']:.1f}%; "
          f"weighted: {summary['weighted_recovery']:.1f}%")
    print("Lowest recovery ratios:")
    print(format_lowest_rates(summary["lowest"]))
    draw_recovery(summary, FIGURE)


if __name__ == "__main__":
    main()
