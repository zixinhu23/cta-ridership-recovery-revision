# Data Dictionary

## Source and scope

The data come from the Chicago Transit Authority Annual Ridership Reports for
calendar years 2019 and 2025. Both source PDFs are in `data/raw/` and were
verified against the official CTA URLs on 2026-12-03.

The reports group rail stations by line and, for some lines, by branch. The
Blue Line requires particular care because Harlem and Western each occur twice:
once on the O'Hare branch and once on the Forest Park branch. The analysis key
is therefore:

```text
station_key = station | line | branch
```

## Annual extraction files

### `data/processed/cta_station_entries_2019.csv`

| Column | Type | Description |
|---|---|---|
| `station_key` | string | Composite station identifier |
| `cta_station_id` | string | Current CTA parent-station ID |
| `id_source` | string | Source used for the ID lookup |
| `station` | string | Canonical CTA station name |
| `line` | string | CTA color line |
| `branch` | string | Report section or branch, when applicable |
| `entries_2018` | integer | Annual station entries in 2018 |
| `entries_2019` | integer | Annual station entries in 2019 |

### `data/processed/cta_station_entries_2025.csv`

| Column | Type | Description |
|---|---|---|
| `station_key` | string | Composite station identifier |
| `cta_station_id` | string | Current CTA parent-station ID |
| `id_source` | string | Source used for the ID lookup |
| `station` | string | Canonical CTA station name |
| `line` | string | CTA color line |
| `branch` | string | Report section or branch, when applicable |
| `entries_2024` | integer | Annual station entries in 2024 |
| `entries_2025` | integer | Annual station entries in 2025 |

Each annual file contains 144 unique station keys. Entrance-level rows are not
used as separate stations; station totals are used instead.

## Analysis file

### `data/processed/cta_station_recovery.csv`

| Column | Type | Description |
|---|---|---|
| `station_key` | string | Composite station identifier |
| `cta_station_id` | string | Unique current CTA parent-station ID |
| `station` | string | Canonical CTA station name |
| `line` | string | CTA color line |
| `branch` | string | Report section or branch, when applicable |
| `entries_2019` | integer | Annual station entries in 2019 |
| `entries_2025` | integer | Annual station entries in 2025 |
| `recovery_pct` | float | `100 * entries_2025 / entries_2019` |
| `comparable` | boolean | Whether the station is included in the comparison |
| `analysis_note` | string | Reason a retained station is not comparable |

The matched file contains 142 station keys after the 2019 base threshold.
`cta_pipeline_audit.json` records the matching, threshold, and exclusion counts
used in the console output and PDF. It also records an explicit spot check for
Western on the Forest Park Blue branch: `comparable=True`, station ID `40220`,
rank 6 of 140, and recovery rate 38.9%.

## Matching and exclusions

- The two reports share 143 station keys.
- The audited lookup in `data/reference/cta_station_ids.csv` uses current CTA
  GTFS parent stations plus the official State/Lake station page. The 2019 file
  has 143 current IDs; Kildare has no current GTFS record and is below the
  analysis threshold. The 2025 file has 144 current IDs.
- Kildare appears only in 2019 and has no 2025 match.
- Damen on the Green Line appears only in 2025 because it reopened in 2024.
- Kostner has 97,285 entries in 2019 and is removed by the 100,000-entry
  threshold, leaving 142 rows.
- Berwyn and Lawrence reopened on July 20, 2025. Their 2025 totals cover only
  part of the year, so they remain in the CSV with `comparable=False`.
- After excluding those two stations, 140 stations enter the recovery analysis.

The `branch` field follows the report section headings. For example,
`Harlem | Blue | Forest Park` and `Harlem | Blue | O'Hare` are distinct
stations. The `Loop` label remains a CTA report group rather than being
recoded as a color line.

## Interpretation notes

- Station entries count boardings, not unique riders.
- Ridership is a usage measure, not a complete measure of accessibility.
- The 2025 station counts include estimated underpaid entries and updated
  farebox/APC processing. The revision applies different underpaid-entry
  adjustment factors by branch, so comparisons with 2019 include both
  ridership change and a measurement change.
- The reported median recovery for the 140 comparable stations is 66.1%.
- The entry-weighted recovery for the same stations is 65.9%.
- The same five lowest stations remain lowest at 50,000-150,000 entry
  thresholds.
