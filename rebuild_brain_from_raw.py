import csv
import json
import os
import pickle
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict

import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def _find_project_root(start_dir: str) -> str:
    cursor = start_dir
    for _ in range(6):
        if os.path.exists(os.path.join(cursor, "app.py")) and os.path.isdir(
            os.path.join(cursor, "frontend")
        ):
            return cursor
        parent = os.path.dirname(cursor)
        if parent == cursor:
            break
        cursor = parent

    # Fallback for this script's expected location: scripts/data/
    return os.path.dirname(os.path.dirname(start_dir))


ROOT = _find_project_root(SCRIPT_DIR)
DATA_RAW_DIR = os.path.join(ROOT, "data", "raw")
DATA_REFERENCE_DIR = os.path.join(ROOT, "data", "reference")
DATA_KNOWLEDGE_DIR = os.path.join(ROOT, "data", "knowledge")


def _resolve_existing(*candidates):
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[0]


DDINTER_GLOB_PREFIX = "ddinter_downloads_code_"
WHO_CSV = _resolve_existing(
    os.path.join(DATA_REFERENCE_DIR, "who_atc_ddd.csv"),
    os.path.join(ROOT, "who_atc_ddd.csv"),
)
DRUGBANK_XML = _resolve_existing(
    os.path.join(DATA_RAW_DIR, "full database.xml"),
    os.path.join(ROOT, "full database.xml"),
)
DRUGBANK_ZIP = _resolve_existing(
    os.path.join(DATA_RAW_DIR, "drugbank_all_full_database.xml.zip"),
    os.path.join(ROOT, "drugbank_all_full_database.xml.zip"),
)
OUT_ORACLE = os.path.join(DATA_KNOWLEDGE_DIR, "clinical_knowledge_base.pkl")
OUT_GENERATED = os.path.join(ROOT, "frontend", "src", "data", "drugSafetyGenerated.json")


def normalize_name(value: str) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"\(.*?\)", " ", text)
    text = re.sub(r"[^a-z0-9\s\-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_drugbank():
    print("📦 Parsing DrugBank data...")
    id_to_name = {}
    id_to_description = {}
    brand_to_generic = {}

    source = None
    stream = None
    zf = None

    if os.path.exists(DRUGBANK_XML):
        source = DRUGBANK_XML
        stream = open(DRUGBANK_XML, "rb")
    elif os.path.exists(DRUGBANK_ZIP):
        zf = zipfile.ZipFile(DRUGBANK_ZIP, "r")
        xml_members = [name for name in zf.namelist() if name.lower().endswith(".xml")]
        if not xml_members:
            raise FileNotFoundError("No XML found inside drugbank_all_full_database.xml.zip")
        source = f"{DRUGBANK_ZIP}:{xml_members[0]}"
        stream = zf.open(xml_members[0], "r")
    else:
        raise FileNotFoundError("DrugBank source not found (expected full database.xml or drugbank_all_full_database.xml.zip)")

    try:
        for _, elem in ET.iterparse(stream, events=("end",)):
            tag_name = elem.tag.split("}", 1)[-1]
            if tag_name != "drug":
                continue

            primary_name = None
            db_id = None
            description = ""

            for child in elem:
                tag = child.tag.split("}", 1)[-1]

                if tag == "name" and child.text:
                    primary_name = normalize_name(child.text)

                if tag == "drugbank-id" and child.attrib.get("primary") == "true" and child.text:
                    db_id = child.text.strip()

                if tag == "description" and child.text:
                    description = child.text.strip()

                if primary_name and tag == "synonyms":
                    for s in child:
                        if s.text:
                            brand_to_generic[normalize_name(s.text)] = primary_name

                if primary_name and tag == "international-brands":
                    for b in child:
                        for c in b:
                            ctag = c.tag.split("}", 1)[-1]
                            if ctag == "name" and c.text:
                                brand_to_generic[normalize_name(c.text)] = primary_name

            if primary_name:
                brand_to_generic[primary_name] = primary_name
                if db_id:
                    id_to_name[db_id] = primary_name
                    id_to_description[db_id] = description

            elem.clear()

        print(f"✅ DrugBank parsed from {source}")
        print(f"   - primary IDs: {len(id_to_name)}")
        print(f"   - brand/synonym map: {len(brand_to_generic)}")
    finally:
        if stream:
            stream.close()
        if zf:
            zf.close()

    return id_to_name, id_to_description, brand_to_generic


def parse_ddinter():
    print("🔠 Parsing DDInter CSV files...")
    interactions = {}
    ddinter_name_by_id = {}

    file_paths = []
    for base_dir in (DATA_REFERENCE_DIR, ROOT):
        if not os.path.isdir(base_dir):
            continue
        for file_name in os.listdir(base_dir):
            if file_name.startswith(DDINTER_GLOB_PREFIX) and file_name.lower().endswith(".csv"):
                file_paths.append(os.path.join(base_dir, file_name))

    file_paths = sorted(set(file_paths))

    if not file_paths:
        raise FileNotFoundError("No DDInter files found (ddinter_downloads_code_*.csv)")

    for path in file_paths:
        file_name = os.path.basename(path)
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        required = {"DDInterID_A", "Drug_A", "DDInterID_B", "Drug_B", "Level"}
        if not required.issubset(set(df.columns)):
            print(f"⚠️ Skipping {file_name} due to unexpected columns")
            continue

        for _, row in df.iterrows():
            id_a = row["DDInterID_A"].strip()
            id_b = row["DDInterID_B"].strip()
            name_a = normalize_name(row["Drug_A"])
            name_b = normalize_name(row["Drug_B"])
            level = str(row["Level"]).strip().capitalize()

            if id_a and name_a:
                ddinter_name_by_id[id_a] = name_a
            if id_b and name_b:
                ddinter_name_by_id[id_b] = name_b

            if not name_a or not name_b:
                continue

            key = tuple(sorted([name_a, name_b]))
            interactions[key] = {
                "severity": level,
                "source": "DDInter 2.0",
                "events": []
            }

    print(f"✅ DDInter parsed")
    print(f"   - ddinter ids mapped: {len(ddinter_name_by_id)}")
    print(f"   - unique interactions: {len(interactions)}")
    return interactions, ddinter_name_by_id


def parse_who_ddd():
    print("🧪 Parsing WHO ATC/DDD...")
    df = pd.read_csv(WHO_CSV, dtype=str, keep_default_na=False)
    required = {"atc_code", "atc_name", "ddd", "uom"}
    if not required.issubset(set(df.columns)):
        raise ValueError("who_atc_ddd.csv missing required columns")

    ddd_map = {}
    who_rows = []

    for _, row in df.iterrows():
        name = normalize_name(row["atc_name"])
        ddd_raw = str(row["ddd"]).strip()
        uom = str(row["uom"]).strip().lower()

        ddd_mg = None
        try:
            val = float(ddd_raw)
            if uom == "g":
                ddd_mg = val * 1000.0
            elif uom == "mcg":
                ddd_mg = val * 0.001
            elif uom == "mg":
                ddd_mg = val
        except Exception:
            ddd_mg = None

        who_rows.append(
            {
                "atc_code": row["atc_code"],
                "atc_name": row["atc_name"],
                "ddd": ddd_raw,
                "uom": row["uom"],
                "ddd_mg": ddd_mg,
            }
        )

        if name and ddd_mg is not None and name not in ddd_map:
            ddd_map[name] = {
                "max_mg": float(ddd_mg),
                "info": f"WHO DDD ({row['atc_code']})"
            }

    print(f"✅ WHO parsed")
    print(f"   - dosage records: {len(ddd_map)}")
    return ddd_map, who_rows


def resolve_name(raw_name: str, id_to_name, ddinter_name_by_id, brand_map):
    raw = str(raw_name or "").strip()
    if raw in id_to_name:
        return id_to_name[raw]
    if raw in ddinter_name_by_id:
        return ddinter_name_by_id[raw]
    n = normalize_name(raw)
    return brand_map.get(n, n)


def build_outputs():
    id_to_name, id_to_description, brand_map = parse_drugbank()
    interactions_raw, ddinter_name_by_id = parse_ddinter()
    who_dosage_map, who_rows = parse_who_ddd()

    interactions_oracle = {}
    interactions_json = []

    for (a, b), meta in interactions_raw.items():
        a2 = resolve_name(a, id_to_name, ddinter_name_by_id, brand_map)
        b2 = resolve_name(b, id_to_name, ddinter_name_by_id, brand_map)
        key = tuple(sorted([a2, b2]))

        interactions_oracle[key] = {
            "severity": meta["severity"],
            "source": meta["source"],
            "events": meta.get("events", [])
        }

        interactions_json.append(
            {
                "drugA": a2.title(),
                "drugB": b2.title(),
                "level": meta["severity"].capitalize(),
            }
        )

    drugbank_json = []
    for dbid, name in id_to_name.items():
        drugbank_json.append(
            {
                "id": dbid,
                "name": name.title(),
                "description": id_to_description.get(dbid, "")
            }
        )

    os.makedirs(os.path.dirname(OUT_ORACLE), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_GENERATED), exist_ok=True)

    oracle = {
        "interactions": interactions_oracle,
        "dosages": who_dosage_map,
        "brand_map": brand_map,
    }

    with open(OUT_ORACLE, "wb") as f:
        pickle.dump(oracle, f)

    generated = {
        "interactions": interactions_json,
        "drugbank": drugbank_json,
        "who_ddd": who_rows,
    }

    with open(OUT_GENERATED, "w", encoding="utf-8") as f:
        json.dump(generated, f, ensure_ascii=False, indent=2)

    print("\n🎉 Rebuild completed")
    print(f"   - Oracle: {OUT_ORACLE}")
    print(f"   - Generated JSON: {OUT_GENERATED}")
    print(f"   - Interactions: {len(interactions_json)}")
    print(f"   - DrugBank entries: {len(drugbank_json)}")


if __name__ == "__main__":
    build_outputs()
