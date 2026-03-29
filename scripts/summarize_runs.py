#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, pstdev
from typing import Any, Dict, Iterable, List, Tuple


Row = Dict[str, Any]
GroupKey = Tuple[str, str, str, str, str]


def parse_int(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def parse_float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def load_rows(path: Path) -> List[Row]:
    with path.open("r", encoding="utf-8", newline="") as fp:
        reader = csv.DictReader(fp)
        return list(reader)


def safe_mean(values: Iterable[float | int | None]) -> float | None:
    cleaned = [float(v) for v in values if v is not None]
    if not cleaned:
        return None
    return mean(cleaned)


def safe_pstdev(values: Iterable[float | int | None]) -> float | None:
    cleaned = [float(v) for v in values if v is not None]
    if not cleaned:
        return None
    if len(cleaned) == 1:
        return 0.0
    return pstdev(cleaned)


def vote_stability_index(votes: List[int]) -> float | None:
    if not votes:
        return None
    counts = Counter(votes)
    modal_count = counts.most_common(1)[0][1]
    return modal_count / len(votes)


def accuracy(correct_runs: int, total_runs: int) -> float | None:
    if total_runs == 0:
        return None
    return correct_runs / total_runs


def rate(count: int, total: int) -> float | None:
    if total == 0:
        return None
    return count / total


def group_key(row: Row) -> GroupKey:
    return (
        row.get("manifest_id", ""),
        row.get("scenario_id", ""),
        row.get("profile_id", ""),
        row.get("translator_model", ""),
        row.get("judge_models", ""),
    )


def is_judge_disagreement(favorable_votes: int | None, total_judges: int | None) -> bool:
    """
    Há disagreement quando a votação não é unânime.
    Com 3 juízes:
      3/3 -> sem disagreement
      2/3 -> disagreement
      1/3 -> disagreement
      0/3 -> sem disagreement
    """
    if favorable_votes is None or total_judges is None:
        return False
    if total_judges <= 0:
        return False
    return 0 < favorable_votes < total_judges


def summarize_group(key: GroupKey, rows: List[Row]) -> Row:
    manifest_id, scenario_id, profile_id, translator_model, judge_models = key

    favorable_votes = [parse_int(row.get("favorable_votes")) for row in rows]
    total_judges = [parse_int(row.get("total_judges")) for row in rows]
    translator_latency_ms = [parse_int(row.get("translator_latency_ms")) for row in rows]
    total_latency_ms = [parse_int(row.get("total_latency_ms")) for row in rows]
    total_tokens = [parse_int(row.get("total_tokens")) for row in rows]
    round_values = [parse_int(row.get("round")) for row in rows]

    outcome_classes = [row.get("outcome_class", "") for row in rows]
    correct_runs = sum(1 for value in outcome_classes if value == "correct")
    semantic_incorrect_runs = sum(1 for value in outcome_classes if value == "semantic_incorrect")
    pipeline_error_runs = sum(1 for value in outcome_classes if value == "pipeline_error")

    favorable_votes_clean = [v for v in favorable_votes if v is not None]

    # Contagens por resultado + padrão de votos
    n_correct_3of3 = 0
    n_correct_2of3 = 0
    n_correct_1of3 = 0
    n_correct_0of3 = 0

    n_incorrect_3of3 = 0
    n_incorrect_2of3 = 0
    n_incorrect_1of3 = 0
    n_incorrect_0of3 = 0

    runs_with_judge_disagreement = 0

    for row in rows:
        outcome = row.get("outcome_class", "")
        votes = parse_int(row.get("favorable_votes"))
        judges = parse_int(row.get("total_judges"))

        if is_judge_disagreement(votes, judges):
            runs_with_judge_disagreement += 1

        if votes is None:
            continue

        if outcome == "correct":
            if votes == 3:
                n_correct_3of3 += 1
            elif votes == 2:
                n_correct_2of3 += 1
            elif votes == 1:
                n_correct_1of3 += 1
            elif votes == 0:
                n_correct_0of3 += 1

        elif outcome == "semantic_incorrect":
            if votes == 3:
                n_incorrect_3of3 += 1
            elif votes == 2:
                n_incorrect_2of3 += 1
            elif votes == 1:
                n_incorrect_1of3 += 1
            elif votes == 0:
                n_incorrect_0of3 += 1

    judge_disagreement_flag = runs_with_judge_disagreement > 0

    return {
        "manifest_id": manifest_id,
        "scenario_id": scenario_id,
        "profile_id": profile_id,
        "translator_model": translator_model,
        "judge_models": judge_models,
        "n_runs": len(rows),
        "n_rounds": len({r for r in round_values if r is not None}),
        "min_round": min((r for r in round_values if r is not None), default=None),
        "max_round": max((r for r in round_values if r is not None), default=None),
        "correct_runs": correct_runs,
        "semantic_incorrect_runs": semantic_incorrect_runs,
        "pipeline_error_runs": pipeline_error_runs,
        "accuracy": accuracy(correct_runs, len(rows)),
        "mean_semantic_incorrect_rate": rate(semantic_incorrect_runs, len(rows)),
        "mean_pipeline_error_rate": rate(pipeline_error_runs, len(rows)),
        "mean_favorable_votes": safe_mean(favorable_votes),
        "sd_favorable_votes": safe_pstdev(favorable_votes),
        "mean_total_judges": safe_mean(total_judges),
        "vsi": vote_stability_index(favorable_votes_clean),
        "judge_disagreement_flag": judge_disagreement_flag,
        "runs_with_judge_disagreement": runs_with_judge_disagreement,
        "judge_disagreement_rate": rate(runs_with_judge_disagreement, len(rows)),
        "n_correct_3of3": n_correct_3of3,
        "n_correct_2of3": n_correct_2of3,
        "n_correct_1of3": n_correct_1of3,
        "n_correct_0of3": n_correct_0of3,
        "n_incorrect_3of3": n_incorrect_3of3,
        "n_incorrect_2of3": n_incorrect_2of3,
        "n_incorrect_1of3": n_incorrect_1of3,
        "n_incorrect_0of3": n_incorrect_0of3,
        "mean_translator_latency_ms": safe_mean(translator_latency_ms),
        "sd_translator_latency_ms": safe_pstdev(translator_latency_ms),
        "mean_total_latency_ms": safe_mean(total_latency_ms),
        "sd_total_latency_ms": safe_pstdev(total_latency_ms),
        "mean_total_tokens": safe_mean(total_tokens),
        "sd_total_tokens": safe_pstdev(total_tokens),
    }


def write_rows(path: Path, rows: List[Row]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)

    if not rows:
        path.write_text("", encoding="utf-8")
        return path

    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Summarize dsm2cli-bench run_summary.csv into cell_summary.csv"
    )
    parser.add_argument(
        "--input",
        default="outputs/aggregated/run_summary.csv",
        help="Input CSV path.",
    )
    parser.add_argument(
        "--output",
        default="outputs/aggregated/cell_summary.csv",
        help="Output CSV path.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)

    rows = load_rows(input_path)

    grouped: Dict[GroupKey, List[Row]] = defaultdict(list)
    for row in rows:
        grouped[group_key(row)].append(row)

    summary_rows = [
        summarize_group(key, group_rows)
        for key, group_rows in sorted(grouped.items())
    ]

    write_rows(output_path, summary_rows)

    print(f"Input rows: {len(rows)}")
    print(f"Experimental cells: {len(summary_rows)}")
    print(f"Output: {output_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())