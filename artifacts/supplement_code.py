# https://github.com/zixinhu23/cta-ridership-recovery-revision
# ETL: scripts/extract_cta_station_entries.py; station_key includes the report branch.
from pathlib import Path

import pandas as pd

from scripts.recovery_plot import draw_recovery

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "cta_station_recovery.csv"
FIGURE = ROOT / "output" / "figures" / "cta_recovery.png"

DTYPES = {
    "station_key": "string",
    "station": "string",
    "line": "string",
    "branch": "string",
    "entries_2019": "Int64",
    "entries_2025": "Int64",
    "recovery_pct": "float64",
    "comparable": "boolean",
    "analysis_note": "string",
}


def load_rides(path: str | Path) -> pd.DataFrame:
    rides = pd.read_csv(path, dtype=DTYPES)
    missing = set(DTYPES).difference(rides.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    rides["station_key"] = rides["station_key"].str.strip()
    if rides["station_key"].duplicated().any():
        raise ValueError("station_key must uniquely identify each station.")
    rides["station"] = rides["station"].str.strip()
    rides["line"] = rides["line"].astype("category")
    rides["branch"] = rides["branch"].fillna("").str.strip()
    return rides


def recovery_table(rides: pd.DataFrame, min_base: int = 100_000) -> pd.DataFrame:
    usable = rides.dropna(
        subset=["station_key", "station", "line", "entries_2019", "entries_2025"]
    ).copy()
    usable = usable[usable["comparable"].fillna(False)]
    # Very small 2019 totals make percentage changes noisy.
    usable = usable[(usable["entries_2019"] >= min_base) & (usable["entries_2025"] > 0)]
    usable["recovery"] = 100 * usable["entries_2025"] / usable["entries_2019"]
    return usable.sort_values("recovery").reset_index(drop=True)


def rate_table(frame: pd.DataFrame) -> str:
    view = frame[["station", "branch", "line", "recovery"]].copy()
    branch = view["branch"].fillna("")
    view["station"] = view["station"].where(branch.eq(""), view["station"] + " [" + branch + "]")
    view["recovery"] = view["recovery"].map("{:.1f}%".format)
    return view[["station", "line", "recovery"]].to_string(index=False)


def summarize_recovery(stations: pd.DataFrame) -> dict[str, object]:
    """Collect the values shared by the console output, chart, and PDF."""
    line_medians = line_profile(stations)
    weighted = 100 * stations["entries_2025"].sum() / stations["entries_2019"].sum()
    return {
        "stations": stations,
        "count": len(stations),
        "median_recovery": float(stations["recovery"].median()),
        "weighted_recovery": float(weighted),
        "lowest": stations.nsmallest(5, "recovery"),
        "highest": stations.nlargest(3, "recovery"),
        "line_medians": line_medians,
    }


def line_profile(stations: pd.DataFrame) -> pd.Series:
    return stations.groupby("line", observed=True)["recovery"].median().sort_values()


def main() -> None:
    rides = load_rides(DATA)
    stations = recovery_table(rides)
    summary = summarize_recovery(stations)
    line_medians = summary["line_medians"]

    print(f"Rows: {len(rides)}; comparable: {summary['count']}")
    print(rides[["station_key", "line", "branch", "entries_2019", "comparable"]].dtypes.to_string())
    print(
        f"Median: {summary['median_recovery']:.1f}%; "
        f"weighted: {summary['weighted_recovery']:.1f}%"
    )
    print(
        f"Line medians: {line_medians.index[0]} {line_medians.iloc[0]:.1f}% "
        f"to {line_medians.index[-1]} {line_medians.iloc[-1]:.1f}%"
    )
    print("Lowest recovery ratios:")
    print(rate_table(summary["lowest"]))
    print("Highest recovery ratios:")
    print(rate_table(summary["highest"].head(2)))

    draw_recovery(summary, FIGURE)


if __name__ == "__main__":
    main()
