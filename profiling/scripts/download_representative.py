from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pyarrow.parquet as pq
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from common import PROFILES, RAW, ROOT, init_dirs, logger, sha256

YEARS = range(2009, 2027)
JAN_2024 = "yellow_tripdata_2024-01.parquet"
TIMEZONE = ZoneInfo("Asia/Bangkok")
PROJECT = ROOT.parent


def download(url: str, target: Path, expected_size: int) -> None:
    temporary = target.with_suffix(".parquet.part")
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=Retry(
            total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504]
        )))
        with session.get(url, stream=True, timeout=(20, 90)) as response:
            response.raise_for_status()
            with temporary.open("wb") as output:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    output.write(chunk)
    if expected_size and temporary.stat().st_size != expected_size:
        raise ValueError(f"Source size differs from recorded size: {target.name}")
    pq.ParquetFile(temporary).close()
    temporary.replace(target)


def prepare(row, catalog, old_hashes, log):
    name, url = row["file_name"], row["url"]
    period = f"{row['year']}-{row['month']:02d}"
    target = RAW / name
    cached = PROJECT / "data" / "yellow_taxi" / "by_year_month" / period / name
    expected_size = int(row["size_bytes"]) if pd.notna(row["size_bytes"]) else 0
    downloaded_at = ""
    if not target.exists() and cached.is_file():
        target = cached
        action = "reused_etl_cache"
    elif target.exists():
        action = "reused_survey_cache"
    else:
        download(url, target, expected_size)
        downloaded_at = datetime.now(TIMEZONE).isoformat(timespec="seconds")
        action = "downloaded"
    actual_size = target.stat().st_size
    if expected_size and actual_size != expected_size:
        raise ValueError(f"Unexpected file size: {target}")
    pq.ParquetFile(target).close()
    digest = sha256(target)
    expected_hash = old_hashes.get(name) or catalog.get(name, {}).get("sha256")
    if expected_hash and expected_hash != digest:
        raise ValueError(f"Checksum differs from recorded source: {name}")
    log.info("%s %s bytes=%s historical_checksum=%s", action, name, actual_size, bool(expected_hash))
    return dict(row, local_path=os.path.relpath(target, ROOT), downloaded_size_bytes=actual_size,
                sha256=digest, acquisition=action, downloaded_at=downloaded_at,
                prior_checksum_matched=bool(expected_hash))


def main():
    init_dirs()
    log = logger("download_representative")
    originals = ROOT / "outputs" / "profiles"
    mf = pd.read_csv(originals / "01_yellow_taxi_file_manifest.csv")
    prior_path = originals / "representative_files_2026-10-30.csv"
    if not prior_path.is_file():
        prior_path = originals / "representative_files.csv"
    prior = pd.read_csv(prior_path) if prior_path.is_file() else pd.DataFrame()
    old_hashes = dict(zip(prior.get("file_name", []), prior.get("sha256", [])))
    catalog = pd.read_csv(PROJECT / "data" / "catalog" / "yellow_taxi_2024_2025.csv")
    catalog = catalog.set_index("file_name").to_dict("index")
    record = catalog[JAN_2024]
    checked_at = datetime.now(TIMEZONE).isoformat(timespec="seconds")
    with requests.head(record["source_url"], timeout=25, allow_redirects=True) as response:
        response.raise_for_status()
        if int(response.headers["Content-Length"]) != int(record["content_length"]):
            raise ValueError("January 2024 CDN size differs from the validated catalog")
        recheck = dict(file_name=JAN_2024, url=response.url, checked_at=checked_at,
                       http_status=response.status_code, size_bytes=int(response.headers["Content-Length"]),
                       last_modified=response.headers.get("Last-Modified"), etag=response.headers.get("ETag"))
    (PROFILES / "2024_01_recheck.json").write_text(json.dumps(recheck, indent=2), encoding="utf-8")
    selected = []
    for year in YEARS:
        if year == 2024:
            row = mf[(mf.year == year) & (mf.month == 1)].iloc[0].to_dict()
            row.update(recheck, format="parquet", access_status="ok",
                       name_valid=True, zero_size=False, duplicate_url=False,
                       selection_reason="January restored using the validated TLC CDN link in the ETL catalog")
        else:
            row = mf[(mf.year == year) & (mf.month == 1) & (mf.access_status == "ok")].iloc[0].to_dict()
            row["selection_reason"] = "January available in original manifest"
        selected.append(row)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda row: prepare(row, catalog, old_hashes, log), selected))
    pd.DataFrame(rows).to_csv(PROFILES / "representative_files.csv", index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
