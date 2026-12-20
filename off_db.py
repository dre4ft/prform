"""Offline Open Food Facts database: CSV export converted to SQLite for fast local queries.

The Open Food Facts CSV export (macrotrack/off_products.csv, or its .csv.gz form)
is converted once into a SQLite database (macrotrack/off_products.db) with a
full-text index. When the online OFF API is unreachable, search and barcode
lookup fall back to this local database transparently.

Usage:
    python off_db.py             # show status, build the database if needed
    python off_db.py --rebuild   # force a full rebuild from the CSV
"""

import csv
import gzip
import os
import re
import sqlite3
import sys
import time

BASE_FOLDER = "macrotrack"
CSV_PATHS = [
    os.path.join(BASE_FOLDER, "off_products.csv"),
    os.path.join(BASE_FOLDER, "off_products.csv.gz"),
    "en.openfoodfacts.org.products.csv",
]
DB_PATH = os.path.join(BASE_FOLDER, "off_products.db")

# canonical column -> accepted CSV header names (Open Food Facts export)
_COLUMN_ALIASES = {
    "code": ["code"],
    "name": ["product_name", "product_name_fr", "generic_name"],
    "brand": ["brands"],
    "kcal": ["energy-kcal_100g"],
    "fat": ["fat_100g"],
    "protein": ["proteins_100g"],
    "carbs": ["carbohydrates_100g"],
}

_FTS = None  # cached: True if the current DB has a full-text index


def csv_path() -> str | None:
    for path in CSV_PATHS:
        if os.path.exists(path):
            return path
    return None


def available() -> bool:
    """True when a local database can be used (CSV present or DB already built)."""
    return csv_path() is not None or os.path.exists(DB_PATH)


def _open_csv(path: str):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return open(path, "r", encoding="utf-8", newline="")


def _num(value) -> float | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        try:
            return float(s.replace(",", "."))
        except ValueError:
            return None


def _columns(fieldnames: list[str]) -> dict[str, str]:
    """Map canonical fields to the actual CSV column names."""
    mapping = {}
    for canonical, aliases in _COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in fieldnames:
                mapping[canonical] = alias
                break
    return mapping


def _rebuild(path: str) -> None:
    global _FTS
    tmp_path = DB_PATH + ".tmp"
    if os.path.exists(tmp_path):
        os.remove(tmp_path)
    conn = sqlite3.connect(tmp_path)
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("""
        CREATE TABLE products (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            brand TEXT NOT NULL DEFAULT '',
            kcal REAL,
            fat REAL,
            protein REAL,
            carbs REAL
        )
    """)
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")

    started = time.time()
    inserted = 0
    skipped = 0
    with _open_csv(path) as f:
        first_line = f.readline()
        f.seek(0)
        delimiter = "\t" if "\t" in first_line else ","
        reader = csv.DictReader(f, delimiter=delimiter)
        if reader.fieldnames:
            reader.fieldnames = [n.lstrip("﻿").strip() for n in reader.fieldnames]
        cols = _columns(reader.fieldnames or [])
        if "code" not in cols:
            raise RuntimeError(f"CSV {path} has no 'code' column (found: {reader.fieldnames})")
        batch = []
        for row in reader:
            code = (row.get(cols["code"]) or "").strip()
            if not code:
                skipped += 1
                continue
            name = ""
            if "name" in cols:
                name = (row.get(cols["name"]) or "").strip()
            brand = ""
            if "brand" in cols:
                brand = (row.get(cols["brand"]) or "").strip()
            batch.append((
                code,
                name,
                brand,
                _num(row.get(cols["kcal"])) if "kcal" in cols else None,
                _num(row.get(cols["fat"])) if "fat" in cols else None,
                _num(row.get(cols["protein"])) if "protein" in cols else None,
                _num(row.get(cols["carbs"])) if "carbs" in cols else None,
            ))
            if len(batch) >= 5000:
                conn.executemany(
                    "INSERT OR IGNORE INTO products(code, name, brand, kcal, fat, protein, carbs) "
                    "VALUES(?,?,?,?,?,?,?)", batch)
                inserted += len(batch)
                batch = []
                if inserted % 100000 < 5000:
                    print(f"  off_db: {inserted} products imported...", flush=True)
        if batch:
            conn.executemany(
                "INSERT OR IGNORE INTO products(code, name, brand, kcal, fat, protein, carbs) "
                "VALUES(?,?,?,?,?,?,?)", batch)
            inserted += len(batch)

    # full-text index when available, LIKE fallback otherwise
    fts = False
    try:
        conn.execute("""
            CREATE VIRTUAL TABLE off_fts USING fts5(code UNINDEXED, name, brand)
        """)
        conn.execute("INSERT INTO off_fts(rowid, code, name, brand) "
                     "SELECT rowid, code, name, brand FROM products")
        conn.execute("CREATE INDEX idx_products_name ON products(name)")
        fts = True
    except sqlite3.OperationalError:
        conn.execute("CREATE INDEX idx_products_name ON products(name)")
        conn.execute("CREATE INDEX idx_products_brand ON products(brand)")

    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('fts', ?)", ("1" if fts else "0",))
    conn.commit()
    conn.close()
    os.replace(tmp_path, DB_PATH)
    _FTS = fts
    print(f"off_db: built {DB_PATH} from {path} "
          f"({inserted} products, {skipped} skipped, fts={'on' if fts else 'off'}, "
          f"{round(time.time() - started, 1)}s)")


def ensure_ready() -> bool:
    """Build the SQLite database from the CSV if needed. True when the DB is usable."""
    global _FTS
    path = csv_path()
    if path is not None:
        needs_build = not os.path.exists(DB_PATH) or os.path.getmtime(path) > os.path.getmtime(DB_PATH)
        if needs_build:
            try:
                _rebuild(path)
            except Exception as e:
                print(f"off_db: build failed ({e}), falling back to existing database if any", file=sys.stderr)
    if not os.path.exists(DB_PATH):
        _FTS = None
        return False
    if _FTS is None:
        try:
            conn = sqlite3.connect(DB_PATH)
            _FTS = conn.execute("SELECT value FROM meta WHERE key='fts'").fetchone()[0] == "1"
            conn.close()
        except sqlite3.Error:
            _FTS = False
    return True


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_product(row: sqlite3.Row) -> dict:
    def grams(value):
        v = value or 0
        return int(round(v))
    return {
        "code": row["code"],
        "name": (row["name"] or f"Product {row['code']}").strip(),
        "brand": (row["brand"] or "").split(",")[0].strip(),
        "kcal": grams(row["kcal"]),
        "fat": grams(row["fat"]),
        "protein": grams(row["protein"]),
        "carbs": grams(row["carbs"]),
        "source": "offline",
    }


def search(query: str, limit: int = 10) -> list[dict]:
    """Search products locally. Returns the same structure as the online results."""
    if not ensure_ready():
        return []
    q = (query or "").strip()
    if not q:
        return []
    conn = _connect()
    try:
        if _FTS:
            tokens = [t for t in re.findall(r"[\w']+", q.lower()) if t]
            if not tokens:
                return []
            match = " OR ".join(f'"{t}"*' for t in tokens)
            try:
                rows = conn.execute(
                    "SELECT p.code, p.name, p.brand, p.kcal, p.fat, p.protein, p.carbs "
                    "FROM off_fts JOIN products p ON p.rowid = off_fts.rowid "
                    "WHERE off_fts MATCH ? ORDER BY bm25(off_fts) LIMIT ?",
                    (match, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = []
        else:
            like = f"%{q.lower()}%"
            rows = conn.execute(
                "SELECT code, name, brand, kcal, fat, protein, carbs FROM products "
                "WHERE lower(name) LIKE ? OR lower(brand) LIKE ? "
                "ORDER BY CASE WHEN lower(name) LIKE ? THEN 0 ELSE 1 END, name LIMIT ?",
                (like, like, like, limit),
            ).fetchall()
        return [_row_to_product(r) for r in rows]
    finally:
        conn.close()


def fetch_barcode(code: str) -> dict | None:
    """Look up a product by barcode in the local database."""
    if not ensure_ready():
        return None
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT code, name, brand, kcal, fat, protein, carbs FROM products WHERE code = ?",
            (str(code),),
        ).fetchone()
        return _row_to_product(row) if row else None
    finally:
        conn.close()


##################################
#CLI
##################################

if __name__ == "__main__":
    force = "--rebuild" in sys.argv
    if force and csv_path() is not None:
        _rebuild(csv_path())
    if os.path.exists(DB_PATH):
        conn = sqlite3.connect(DB_PATH)
        count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        conn.close()
        print(f"off_db: {DB_PATH} ready ({count} products)")
    else:
        print("off_db: no database yet — place off_products.csv (or .csv.gz) in macrotrack/")
    if not force and csv_path() is not None:
        print("off_db: CSV found:", csv_path())
