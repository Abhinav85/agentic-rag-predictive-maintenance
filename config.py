"""Where the app reads its data from.

The inherited code hard-coded `data/` and `chroma_store/` as paths relative to
the current working directory. Making them configurable lets the *same* code
run on either dataset:

    (default)                                   -> original demo data (M01-M20)
    FORGEIQ_DATA_DIR=data/customer \
    FORGEIQ_CHROMA_DIR=chroma_store_customer    -> customer workbook, converted

Paths resolve against the repo root, so the app no longer depends on the
directory it was launched from.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / os.getenv("FORGEIQ_DATA_DIR", "data")
CHROMA_DIR = ROOT / os.getenv("FORGEIQ_CHROMA_DIR", "chroma_store")

SENSOR_CSV = DATA_DIR / "sensor_data.csv"
MAINTENANCE_CSV = DATA_DIR / "maintenance_logs.csv"
# Optional extra text corpora. The inherited retriever is documented as
# searching "maintenance manuals and past maintenance logs", but only logs
# were ever ingested. These are picked up when present.
EXTRA_CORPUS_CSVS = [DATA_DIR / "technician_notes.csv", DATA_DIR / "manuals_sops.csv"]
GLOBAL_THRESHOLDS_JSON = DATA_DIR / "global_thresholds.json"

WORKBOOK = ROOT / os.getenv("FORGEIQ_WORKBOOK", "data/customer/workbook.xlsx")
SOP_APPLICABILITY = ROOT / "investigation" / "sop_applicability.yaml"
