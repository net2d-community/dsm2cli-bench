from __future__ import annotations

import csv
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List

from .models import RunMeta, RunSummaryRow

JsonDict = Dict[str, Any]


def _get(data: JsonDict, *keys: str, default: Any = None) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


def _as_list_of_strings(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def _join_pipe(values: Iterable[Any]) -> str:
    cleaned = [str(v) for v in values if v is not None and str(v) != ""]
    return "|".join(cleaned)


def classify_outcome(response_payload: JsonDict) -> str:
    summary = response_payload.get("summary", {}) if isinstance(response_payload, dict) else {}

    if summary.get("pipeline_error") is True:
        return "pipeline_error"

    final_outcome = summary.get("final_outcome")
    final_verdict = summary.get("final_verdict")

    if final_outcome == "correct" or final_verdict == "correct":
        return "correct"

    return "semantic_incorrect"


def summarize_response(meta: RunMeta, response_payload: JsonDict) -> RunSummaryRow:
    run = response_payload.get("run", {}) if isinstance(response_payload, dict) else {}
    translation = response_payload.get("translation", {}) if isinstance(response_payload, dict) else {}
    judging = response_payload.get("judging", {}) if isinstance(response_payload, dict) else {}
    summary = response_payload.get("summary", {}) if isinstance(response_payload, dict) else {}
    telemetry = response_payload.get("telemetry", {}) if isinstance(response_payload, dict) else {}

    judge_models = _as_list_of_strings(run.get("judge_models"))
    semantic_failure_set = _as_list_of_strings(summary.get("semantic_failure_set"))

    agreement = (
        summary.get("judge_agreement_profile", {})
        if isinstance(summary.get("judge_agreement_profile"), dict)
        else {}
    )

    return RunSummaryRow(
        manifest_id=meta.manifest_id,
        scenario_id=meta.scenario_id,
        profile_id=meta.profile_id,
        repetition=meta.repetition,
        round=meta.round,
        run_name=meta.run_name,
        schema_version=response_payload.get("schema_version"),
        run_id=run.get("run_id"),
        request_id=run.get("request_id"),
        api_version=run.get("api_version"),
        translator_model=run.get("translator_model"),
        judge_models=_join_pipe(judge_models),
        translation_status=translation.get("status"),
        total_judges=int(judging.get("total_judges", 0) or 0),
        favorable_votes=int(judging.get("favorable_votes", 0) or 0),
        final_verdict=summary.get("final_verdict"),
        final_outcome=summary.get("final_outcome"),
        outcome_class=classify_outcome(response_payload),
        semantic_failure_set=_join_pipe(semantic_failure_set),
        semantic_primary_category=summary.get("semantic_primary_category"),
        pipeline_error=bool(summary.get("pipeline_error", False)),
        pipeline_error_type=summary.get("pipeline_error_type"),
        majority_threshold=summary.get("majority_threshold"),
        correct_votes=int(agreement.get("correct_votes", 0) or 0),
        incorrect_votes=int(agreement.get("incorrect_votes", 0) or 0),
        translator_latency_ms=_get(telemetry, "translator_latency_ms"),
        total_latency_ms=_get(telemetry, "total_latency_ms"),
        total_tokens=_get(telemetry, "tokens", "total_tokens"),
    )


def write_summary_csv(path: str | Path, rows: Iterable[RunSummaryRow]) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    row_dicts = [asdict(row) for row in rows]
    if not row_dicts:
        output_path.write_text("", encoding="utf-8")
        return output_path

    fieldnames = list(row_dicts[0].keys())

    with output_path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(row_dicts)

    return output_path