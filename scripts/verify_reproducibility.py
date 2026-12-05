from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import pandas as pd

from scripts.extract_cta_station_entries import (
    PROCESSED,
    build_annual_frames,
    build_audit,
    build_recovery_table,
)

ROOT = Path(__file__).resolve().parents[1]

MANIFEST = ROOT / "data" / "SOURCE_MANIFEST.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def assert_bytes_equal(generated: pd.DataFrame, expected_path: Path) -> None:
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as stream:
        generated_path = Path(stream.name)
    try:
        generated.to_csv(generated_path, index=False)
        generated_bytes = generated_path.read_bytes()
        expected_bytes = expected_path.read_bytes()
        if generated_bytes != expected_bytes:
            generated_frame = pd.read_csv(generated_path)
            expected_frame = pd.read_csv(expected_path)
            pd.testing.assert_frame_equal(
                generated_frame,
                expected_frame,
                check_dtype=False,
                check_exact=False,
                rtol=1e-12,
                atol=1e-12,
            )
            raise AssertionError(f"Data values match but CSV bytes differ: {expected_path.name}")
    finally:
        generated_path.unlink(missing_ok=True)


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    for source in manifest["sources"]:
        path = ROOT / source["path"]
        assert path.stat().st_size == source["bytes"], path
        assert sha256(path) == source["sha256"], path

    for reference in manifest["reference"]:
        path = ROOT / reference["path"]
        assert path.stat().st_size == reference["bytes"], path
        assert sha256(path) == reference["sha256"], path

    for processed in manifest["processed"]:
        path = ROOT / processed["path"]
        assert sha256(path) == processed["sha256"], path

    frames = build_annual_frames()
    for year, frame in frames.items():
        assert_bytes_equal(frame, PROCESSED / f"cta_station_entries_{year}.csv")

    recovery = build_recovery_table(frames)
    assert_bytes_equal(recovery, PROCESSED / "cta_station_recovery.csv")
    generated_audit = build_audit(frames, recovery)
    expected_audit = json.loads(
        (PROCESSED / "cta_pipeline_audit.json").read_text(encoding="utf-8")
    )
    if generated_audit != expected_audit:
        raise AssertionError("Rebuilt audit does not match cta_pipeline_audit.json")

    print("REPRODUCIBILITY: PASS")
    print("Official source hashes: verified")
    print("Station-ID reference hash: verified")
    print("Processed CSV hashes: verified")
    print("Pipeline audit rebuild: verified")
    print(
        "Raw-PDF rebuild: "
        f"{len(frames[2019])} / {len(frames[2025])} annual rows, "
        f"{len(recovery)} recovery rows"
    )


if __name__ == "__main__":
    main()
