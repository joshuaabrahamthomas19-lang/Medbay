import argparse
import csv
import json
import os
import random
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Dict, List, Tuple

import requests


SEVERITY_ORDER = {
    "No Risk": 0,
    "Safe": 0,
    "Minor": 1,
    "Moderate": 2,
    "Major": 3,
}


def normalize_name(value: str) -> str:
    return " ".join((value or "").strip().lower().split())


def normalize_label(value: str) -> str:
    text = (value or "").strip().lower()
    if text in ("major",):
        return "Major"
    if text in ("moderate",):
        return "Moderate"
    if text in ("minor",):
        return "Minor"
    if text in ("safe", "no risk", "none", "no interaction"):
        return "No Risk"
    return "No Risk"


def pick_higher_severity(a: str, b: str) -> str:
    return a if SEVERITY_ORDER.get(a, 0) >= SEVERITY_ORDER.get(b, 0) else b


def load_clinical_pairs(data_path: str) -> List[Dict[str, str]]:
    with open(data_path, "r", encoding="utf-8-sig") as handle:
        data = json.load(handle)

    merged: Dict[Tuple[str, str], Dict[str, str]] = {}
    for row in data.get("interactions", []):
        a = normalize_name(str(row.get("drugA", "")))
        b = normalize_name(str(row.get("drugB", "")))
        if not a or not b:
            continue
        pair = tuple(sorted((a, b)))
        label = normalize_label(str(row.get("level", "Moderate")))
        existing = merged.get(pair)
        if existing is None:
            merged[pair] = {
                "drug_a": pair[0],
                "drug_b": pair[1],
                "clinical_label": label,
            }
        else:
            existing["clinical_label"] = pick_higher_severity(existing["clinical_label"], label)

    return list(merged.values())


def score_pair(endpoint: str, pair_row: Dict[str, str], timeout_s: int) -> Dict[str, object]:
    payload = {"drugs": [pair_row["drug_a"], pair_row["drug_b"]]}
    started = time.time()

    try:
        resp = requests.post(endpoint, json=payload, timeout=timeout_s)
        elapsed_ms = int((time.time() - started) * 1000)
        resp.raise_for_status()
        body = resp.json()

        interactions = body.get("interactions") or []
        unknown = body.get("unknown_drugs") or []

        if interactions:
            first = interactions[0]
            model_label = normalize_label(str(first.get("severity", "No Risk")))
            risk_score = first.get("risk_score")
            ddinter_level = first.get("ddinter_level")
            source_conf = first.get("source_confidence")
        else:
            model_label = "No Risk"
            risk_score = None
            ddinter_level = None
            source_conf = None

        return {
            "drug_a": pair_row["drug_a"],
            "drug_b": pair_row["drug_b"],
            "clinical_label": pair_row["clinical_label"],
            "model_label": model_label,
            "match": model_label == pair_row["clinical_label"],
            "risk_score": risk_score,
            "ddinter_level": ddinter_level,
            "source_confidence": source_conf,
            "unknown_count": len(unknown),
            "http_status": resp.status_code,
            "latency_ms": elapsed_ms,
            "error": "",
        }
    except Exception as exc:
        elapsed_ms = int((time.time() - started) * 1000)
        return {
            "drug_a": pair_row["drug_a"],
            "drug_b": pair_row["drug_b"],
            "clinical_label": pair_row["clinical_label"],
            "model_label": "No Risk",
            "match": False,
            "risk_score": None,
            "ddinter_level": None,
            "source_confidence": None,
            "unknown_count": None,
            "http_status": None,
            "latency_ms": elapsed_ms,
            "error": str(exc),
        }


def confusion_matrix(rows: List[Dict[str, object]]) -> Dict[str, Dict[str, int]]:
    labels = ["No Risk", "Minor", "Moderate", "Major"]
    matrix = {truth: {pred: 0 for pred in labels} for truth in labels}
    for row in rows:
        truth = str(row["clinical_label"])
        pred = str(row["model_label"])
        if truth not in matrix:
            matrix[truth] = {lab: 0 for lab in labels}
        if pred not in matrix[truth]:
            for truth_key in matrix:
                matrix[truth_key].setdefault(pred, 0)
        matrix[truth][pred] += 1
    return matrix


def summarize(rows: List[Dict[str, object]]) -> Dict[str, object]:
    total = len(rows)
    errors = sum(1 for row in rows if row.get("error"))
    valid = total - errors
    matches = sum(1 for row in rows if row.get("match"))

    by_label = Counter(str(row["clinical_label"]) for row in rows)
    by_pred = Counter(str(row["model_label"]) for row in rows)
    abs_class_delta = []
    for row in rows:
        t = SEVERITY_ORDER.get(str(row["clinical_label"]), 0)
        p = SEVERITY_ORDER.get(str(row["model_label"]), 0)
        abs_class_delta.append(abs(t - p))

    latencies = [int(row["latency_ms"]) for row in rows if row.get("latency_ms") is not None]
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None

    return {
        "total_pairs": total,
        "valid_pairs": valid,
        "error_pairs": errors,
        "exact_matches": matches,
        "exact_accuracy_pct": round((matches / total) * 100.0, 2) if total else 0.0,
        "mean_abs_severity_delta": round(sum(abs_class_delta) / len(abs_class_delta), 4) if abs_class_delta else 0.0,
        "avg_latency_ms": avg_latency,
        "clinical_label_distribution": dict(by_label),
        "model_label_distribution": dict(by_pred),
        "confusion_matrix": confusion_matrix(rows),
    }


def write_outputs(output_dir: str, rows: List[Dict[str, object]], summary: Dict[str, object]) -> Tuple[str, str]:
    os.makedirs(output_dir, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    csv_path = os.path.join(output_dir, f"clinical_benchmark_10k_{stamp}.csv")
    json_path = os.path.join(output_dir, f"clinical_benchmark_10k_summary_{stamp}.json")

    fieldnames = [
        "drug_a",
        "drug_b",
        "clinical_label",
        "model_label",
        "match",
        "risk_score",
        "ddinter_level",
        "source_confidence",
        "unknown_count",
        "http_status",
        "latency_ms",
        "error",
    ]

    with open(csv_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)

    return csv_path, json_path


def main():
    parser = argparse.ArgumentParser(description="Run 10k clinical pair benchmark against /scan endpoint.")
    parser.add_argument("--data", default=os.path.join("frontend", "src", "data", "drugSafetyGenerated.json"))
    parser.add_argument("--endpoint", default="http://127.0.0.1:8000/scan")
    parser.add_argument("--sample-size", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--output-dir", default="benchmark_outputs")
    args = parser.parse_args()

    clinical_pairs = load_clinical_pairs(args.data)
    if not clinical_pairs:
        raise RuntimeError("No clinical pairs found in source data.")

    rng = random.Random(args.seed)
    rng.shuffle(clinical_pairs)
    selected = clinical_pairs[: min(args.sample_size, len(clinical_pairs))]

    print(f"Loaded unique clinically labeled pairs: {len(clinical_pairs)}")
    print(f"Selected pairs for run: {len(selected)}")
    print(f"Endpoint: {args.endpoint}")
    print(f"Workers: {args.workers}")

    rows: List[Dict[str, object]] = []
    started = time.time()
    completed = 0

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [pool.submit(score_pair, args.endpoint, row, args.timeout) for row in selected]
        for future in as_completed(futures):
            rows.append(future.result())
            completed += 1
            if completed % 500 == 0 or completed == len(selected):
                elapsed = time.time() - started
                rate = completed / max(elapsed, 0.001)
                print(f"Progress: {completed}/{len(selected)} ({rate:.1f} pairs/sec)")

    total_elapsed = round(time.time() - started, 2)
    summary = summarize(rows)
    summary.update(
        {
            "run_seconds": total_elapsed,
            "sample_size_requested": args.sample_size,
            "sample_size_effective": len(selected),
            "endpoint": args.endpoint,
            "seed": args.seed,
            "workers": args.workers,
            "source_data": args.data,
            "run_utc": datetime.utcnow().isoformat() + "Z",
        }
    )

    csv_path, json_path = write_outputs(args.output_dir, rows, summary)

    print("\n=== BENCHMARK SUMMARY ===")
    print(json.dumps(summary, indent=2))
    print(f"\nDetailed CSV: {csv_path}")
    print(f"Summary JSON: {json_path}")


if __name__ == "__main__":
    main()
