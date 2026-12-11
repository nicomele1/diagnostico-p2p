"""Download the BPI Challenge 2019 event log and convert it incrementally to parquet.

The XES file (~730 MB) is parsed with ``lxml.etree.iterparse``: each ``<trace>`` is turned
into one case row and its events, then cleared from memory. Rows are flushed to parquet in
batches, so peak memory stays far below the size of the log.

Outputs (in ``data/processed``):

* ``events.parquet``: one row per event (case_id, event_index, activity, timestamp, resource,
  user, net_worth_eur).
* ``cases.parquet``: one row per case (purchase item) with its attributes.

Run with ``make data``. After a successful conversion the XES is deleted (the download URL is
recorded in ``data/raw/SOURCES.md``), unless ``--keep-xes`` is given.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests
from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
XES_PATH = RAW_DIR / "BPI_Challenge_2019.xes"
EVENTS_PATH = PROCESSED_DIR / "events.parquet"
CASES_PATH = PROCESSED_DIR / "cases.parquet"

FIGSHARE_API = "https://api.figshare.com/v2/articles/12715853"
# Mirror on 4TU.ResearchData (same file, same MD5), used when figshare fails.
MIRROR_URL = (
    "https://data.4tu.nl/file/35ed7122-966a-484e-a0e1-749b64e3366d/"
    "864493d1-3a58-47f6-ad6f-27f95f995828"
)
EXPECTED_MD5 = "4eb909242351193a61e1c15b9c3cc814"
EXPECTED_SIZE = 728_558_522

# XES trace attribute -> case column.
CASE_ATTRIBUTES = {
    "concept:name": "case_id",
    "Purchasing Document": "purchasing_document",
    "Item": "item",
    "Item Type": "item_type",
    "GR-Based Inv. Verif.": "gr_based_iv",
    "Goods Receipt": "goods_receipt",
    "Source": "source",
    "Purch. Doc. Category name": "doc_category",
    "Company": "company",
    "Spend classification text": "spend_classification",
    "Spend area text": "spend_area",
    "Sub spend area text": "sub_spend_area",
    "Vendor": "vendor",
    "Name": "vendor_name",
    "Document Type": "document_type",
    "Item Category": "item_category",
}
BOOL_CASE_COLUMNS = {"gr_based_iv", "goods_receipt"}

# XES event attribute -> event column.
EVENT_ATTRIBUTES = {
    "concept:name": "activity",
    "time:timestamp": "timestamp",
    "org:resource": "resource",
    "User": "user",
    "Cumulative net worth (EUR)": "net_worth_eur",
}

CASE_SCHEMA = pa.schema(
    [
        (col, pa.bool_() if col in BOOL_CASE_COLUMNS else pa.string())
        for col in CASE_ATTRIBUTES.values()
    ]
)
EVENT_SCHEMA = pa.schema(
    [
        ("case_id", pa.string()),
        ("event_index", pa.int32()),  # position of the event inside its trace in the XES
        ("activity", pa.string()),
        ("timestamp", pa.timestamp("ms", tz="UTC")),
        ("resource", pa.string()),
        ("user", pa.string()),
        ("net_worth_eur", pa.float64()),
    ]
)


# --- Download ---------------------------------------------------------------------------


def resolve_download_url(timeout: int = 60) -> str:
    """Direct URL of the XES file from the figshare API."""
    resp = requests.get(FIGSHARE_API, timeout=timeout)
    resp.raise_for_status()
    files = [f for f in resp.json()["files"] if f["name"].endswith(".xes")]
    if not files:
        raise RuntimeError("No .xes file listed in the figshare article")
    return files[0]["download_url"]


def md5sum(path: Path, chunk: int = 1 << 20) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            digest.update(block)
    return digest.hexdigest()


def _stream_to(url: str, dest: Path, timeout: int = 120) -> None:
    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        tmp = dest.with_suffix(".part")
        with tmp.open("wb") as fh:
            shutil.copyfileobj(resp.raw, fh, length=1 << 20)
    tmp.replace(dest)


def download(dest: Path = XES_PATH) -> Path:
    """Download the XES (figshare first, 4TU mirror second) and verify size and MD5."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == EXPECTED_SIZE:
        print(f"[download] {dest.name} already present")
        return dest
    errors = []
    for label, get_url in (("figshare", resolve_download_url), ("4TU", lambda: MIRROR_URL)):
        try:
            _stream_to(get_url(), dest)
        except (requests.RequestException, RuntimeError) as exc:
            errors.append(f"{label}: {exc}")
            continue
        if dest.stat().st_size == EXPECTED_SIZE and md5sum(dest) == EXPECTED_MD5:
            print(f"[download] {dest.name} from {label}, MD5 verified")
            return dest
        errors.append(f"{label}: size or MD5 mismatch")
        dest.unlink()
    raise RuntimeError("Download failed: " + "; ".join(errors))


# --- Conversion -------------------------------------------------------------------------


def _value(elem: etree._Element) -> str | None:
    return elem.get("value")


def _parse_bool(text: str | None) -> bool | None:
    return None if text is None else text.lower() == "true"


class _Buffer:
    """Accumulates rows column-wise and flushes them to a parquet writer."""

    def __init__(self, path: Path, schema: pa.Schema) -> None:
        self.schema = schema
        self.writer = pq.ParquetWriter(path, schema, compression="zstd")
        self.columns: dict[str, list] = {name: [] for name in schema.names}
        self.rows = 0

    def append(self, row: dict) -> None:
        for name, values in self.columns.items():
            values.append(row.get(name))
        self.rows += 1

    def flush(self) -> None:
        if not self.columns[self.schema.names[0]]:
            return
        table = pa.table(self.columns, schema=self.schema)
        self.writer.write_table(table)
        for values in self.columns.values():
            values.clear()

    def close(self) -> None:
        self.flush()
        self.writer.close()


def convert(
    xes_path: Path = XES_PATH,
    events_path: Path = EVENTS_PATH,
    cases_path: Path = CASES_PATH,
    batch_cases: int = 20_000,
) -> tuple[int, int]:
    """Stream the XES into ``events.parquet`` and ``cases.parquet``. Returns (cases, events)."""
    events_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_events = events_path.with_suffix(".tmp.parquet")
    tmp_cases = cases_path.with_suffix(".tmp.parquet")
    event_schema_raw = EVENT_SCHEMA.set(
        EVENT_SCHEMA.get_field_index("timestamp"), pa.field("timestamp", pa.string())
    )
    events = _Buffer(tmp_events, event_schema_raw)
    cases = _Buffer(tmp_cases, CASE_SCHEMA)

    context = etree.iterparse(str(xes_path), events=("end",), tag=("trace",), huge_tree=True)
    for _, trace in context:
        case: dict = {}
        for child in trace:
            if child.tag == "event":
                continue
            column = CASE_ATTRIBUTES.get(child.get("key"))
            if column:
                raw = _value(child)
                case[column] = _parse_bool(raw) if column in BOOL_CASE_COLUMNS else raw
        case_id = case["case_id"]
        for idx, event in enumerate(trace.iterfind("event")):
            row = {"case_id": case_id, "event_index": idx}
            for attr in event:
                column = EVENT_ATTRIBUTES.get(attr.get("key"))
                if column:
                    raw = _value(attr)
                    row[column] = float(raw) if column == "net_worth_eur" else raw
            events.append(row)
        cases.append(case)
        # Free the processed trace and its already-parsed siblings.
        trace.clear()
        while trace.getprevious() is not None:
            del trace.getparent()[0]
        if cases.rows % batch_cases == 0:
            events.flush()
            cases.flush()
    events.close()
    cases.close()

    _finalize_events(tmp_events, events_path)
    tmp_cases.replace(cases_path)
    return cases.rows, events.rows


def _finalize_events(tmp_path: Path, final_path: Path) -> None:
    """Cast timestamps to UTC datetimes, one row group at a time."""
    source = pq.ParquetFile(tmp_path)
    with pq.ParquetWriter(final_path, EVENT_SCHEMA, compression="zstd") as writer:
        for i in range(source.num_row_groups):
            table = source.read_row_group(i)
            # XES timestamps are ISO 8601 with "Z"; arrow parses them directly.
            ts = pc.cast(table["timestamp"], pa.timestamp("ms", tz="UTC"))
            table = table.set_column(table.schema.get_field_index("timestamp"), "timestamp", ts)
            writer.write_table(table.cast(EVENT_SCHEMA))
    tmp_path.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep-xes", action="store_true", help="do not delete the XES")
    args = parser.parse_args()
    free_gb = shutil.disk_usage(ROOT).free / 1e9
    print(f"[disk] {free_gb:.1f} GB free")
    if free_gb < 1.5:
        raise SystemExit("Need at least 1.5 GB free for the download and conversion")
    xes = download()
    n_cases, n_events = convert(xes)
    print(f"[convert] {n_cases:,} cases, {n_events:,} events -> {PROCESSED_DIR.relative_to(ROOT)}")
    if not args.keep_xes:
        xes.unlink()
        print(f"[cleanup] deleted {xes.name}; re-download with `make data`")


if __name__ == "__main__":
    main()
