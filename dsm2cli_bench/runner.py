from __future__ import annotations

import argparse
import csv
import random
import traceback
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from .client import Dsm2CliBenchClient
from .models import ManifestSpec, ProfileSpec, RunMeta, RunSummaryRow, ScenarioSpec
from .storage import ArtifactStorage
from .summarize import summarize_response, write_summary_csv

JsonDict = Dict[str, Any]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")


def build_run_name(
    scenario_id: str,
    profile_id: str,
    round_index: int,
    repetition: int,
    timestamp: str | None = None,
) -> str:
    stamp = timestamp or utc_now_stamp()
    return f"{stamp}__{scenario_id}__{profile_id}__round{round_index:02d}__r{repetition:02d}"


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def append_summary_csv(path: Path, rows: Iterable[RunSummaryRow]) -> Path:
    rows = list(rows)
    ensure_parent(path)

    if not rows:
        if not path.exists():
            path.write_text("", encoding="utf-8")
        return path

    row_dicts = [asdict(row) for row in rows]
    fieldnames = list(row_dicts[0].keys())
    file_exists = path.exists() and path.stat().st_size > 0

    with path.open("a", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerows(row_dicts)

    return path


def overwrite_summary_csv(path: Path, rows: Iterable[RunSummaryRow]) -> Path:
    rows = list(rows)
    ensure_parent(path)

    if not rows:
        path.write_text("", encoding="utf-8")
        return path

    row_dicts = [asdict(row) for row in rows]
    fieldnames = list(row_dicts[0].keys())

    with path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(row_dicts)

    return path


def load_manifest(project_root: Path, manifest_arg: str) -> ManifestSpec:
    manifest_path = Path(manifest_arg)
    if not manifest_path.is_absolute():
        manifest_path = project_root / manifest_path
    return ManifestSpec.from_path(manifest_path)


def resolve_scenario_path(project_root: Path, scenario_ref: str) -> Path:
    path = Path(scenario_ref)
    if path.is_absolute():
        return path
    if path.exists():
        return path
    return project_root / "scenarios" / scenario_ref


def resolve_profile_path(project_root: Path, profile_ref: str) -> Path:
    path = Path(profile_ref)
    if path.is_absolute():
        return path
    if path.exists():
        return path
    return project_root / "profiles" / profile_ref


def load_scenarios(project_root: Path, manifest: ManifestSpec) -> List[ScenarioSpec]:
    return [ScenarioSpec.from_path(resolve_scenario_path(project_root, ref)) for ref in manifest.scenarios]


def load_profiles(project_root: Path, manifest: ManifestSpec) -> List[ProfileSpec]:
    return [ProfileSpec.from_path(resolve_profile_path(project_root, ref)) for ref in manifest.profiles]


def filter_scenarios(scenarios: List[ScenarioSpec], only_scenario: str | None) -> List[ScenarioSpec]:
    if not only_scenario:
        return scenarios
    return [scenario for scenario in scenarios if scenario.scenario_id == only_scenario]


def filter_profiles(profiles: List[ProfileSpec], only_profile: str | None) -> List[ProfileSpec]:
    if not only_profile:
        return profiles
    return [profile for profile in profiles if profile.profile_id == only_profile]


def compute_majority_threshold(total_judges: int) -> int:
    if total_judges <= 0:
        return 0
    return (total_judges // 2) + 1


def synthesize_pipeline_error_response(
    *,
    profile: ProfileSpec,
    exception: Exception,
    started_at: str,
    finished_at: str,
    api_version: str,
) -> JsonDict:
    error_message = str(exception).strip() or exception.__class__.__name__
    return {
        "schema_version": "bench-synth-1",
        "run": {
            "run_id": None,
            "request_id": None,
            "api_version": api_version,
            "timestamp_start": started_at,
            "timestamp_end": finished_at,
            "translator_model": profile.translator.model,
            "judge_models": [judge.model for judge in profile.judges],
        },
        "translation": {
            "status": "error",
            "cli_lines": [],
            "raw_text": None,
            "normalization_version": None,
            "normalized_cli_lines": [],
        },
        "judging": {
            "total_judges": len(profile.judges),
            "favorable_votes": 0,
            "votes": [],
        },
        "summary": {
            "final_verdict": "error",
            "final_outcome": "pipeline_error",
            "semantic_failure_set": [],
            "semantic_primary_category": None,
            "pipeline_error": True,
            "pipeline_error_type": "client_exception",
            "majority_threshold": compute_majority_threshold(len(profile.judges)),
            "judge_agreement_profile": {
                "correct_votes": 0,
                "incorrect_votes": 0,
            },
        },
        "telemetry": {
            "translator_latency_ms": None,
            "judges_latency_ms": {},
            "total_latency_ms": None,
            "tokens": {
                "translator": None,
                "judges": {},
                "total_tokens": None,
            },
            "retries": None,
        },
        "artifacts": {
            "bench_error": {
                "type": exception.__class__.__name__,
                "message": error_message,
                "traceback": traceback.format_exc(),
            }
        },
    }


def execute_one(
    *,
    client: Dsm2CliBenchClient,
    storage: ArtifactStorage,
    manifest: ManifestSpec,
    scenario: ScenarioSpec,
    profile: ProfileSpec,
    repetition: int,
    round_index: int,
) -> Tuple[RunMeta, JsonDict, RunSummaryRow, Dict[str, str]]:
    started_at = utc_now_iso()
    run_name = build_run_name(
        scenario_id=scenario.scenario_id,
        profile_id=profile.profile_id,
        round_index=round_index,
        repetition=repetition,
    )

    payload = profile.to_request_payload(scenario)

    try:
        response = client.translate(payload)
    except Exception as exc:
        finished_at = utc_now_iso()
        response = synthesize_pipeline_error_response(
            profile=profile,
            exception=exc,
            started_at=started_at,
            finished_at=finished_at,
            api_version=manifest.api_version,
        )
    else:
        finished_at = utc_now_iso()

    meta = RunMeta(
        manifest_id=manifest.manifest_id,
        scenario_id=scenario.scenario_id,
        profile_id=profile.profile_id,
        repetition=repetition,
        round=round_index,
        run_name=run_name,
        started_at=started_at,
        finished_at=finished_at,
        api_base_url=manifest.api_base_url,
        api_version=manifest.api_version,
    )

    artifact_paths = storage.save_run(
        run_name=run_name,
        request_payload=payload,
        response_payload=response,
        meta=meta.to_dict(),
    )

    row = summarize_response(meta, response)
    return meta, response, row, artifact_paths


def build_round_tasks(
    *,
    scenarios: List[ScenarioSpec],
    profiles: List[ProfileSpec],
    randomize_within_round: bool,
    base_seed: int | None,
    round_index: int,
) -> List[Tuple[ScenarioSpec, ProfileSpec]]:
    tasks = [(scenario, profile) for scenario in scenarios for profile in profiles]

    if not randomize_within_round:
        return tasks

    if base_seed is None:
        random.shuffle(tasks)
        return tasks

    round_rng = random.Random(base_seed + round_index - 1)
    round_rng.shuffle(tasks)
    return tasks


def run_manifest(
    *,
    project_root: Path,
    manifest_path: str,
    append_global_summary: bool = True,
    overwrite_global_summary: bool = False,
    only_scenario: str | None = None,
    only_profile: str | None = None,
    seed_override: int | None = None,
) -> List[RunSummaryRow]:
    manifest = load_manifest(project_root, manifest_path)
    scenarios = filter_scenarios(load_scenarios(project_root, manifest), only_scenario)
    profiles = filter_profiles(load_profiles(project_root, manifest), only_profile)

    if not scenarios:
        raise SystemExit("Nenhum cenário selecionado após aplicar o filtro.")
    if not profiles:
        raise SystemExit("Nenhum perfil selecionado após aplicar o filtro.")

    round_count = manifest.round_count
    base_seed = seed_override if seed_override is not None else manifest.seed

    client = Dsm2CliBenchClient(
        base_url=manifest.api_base_url,
        timeout_s=manifest.timeout_seconds,
        api_version=manifest.api_version,
    )
    storage = ArtifactStorage(project_root / "outputs" / "raw")

    rows: List[RunSummaryRow] = []
    runs_per_round = len(scenarios) * len(profiles)
    total_runs = runs_per_round * round_count
    current = 0

    print(f"Manifest: {manifest.manifest_id}")
    print(f"Scenarios: {len(scenarios)} | Profiles: {len(profiles)} | Rounds: {round_count}")
    print(f"Randomize within round: {manifest.randomize_within_round}")
    if base_seed is not None:
        print(f"Seed: {base_seed}")
    if only_scenario:
        print(f"Scenario filter: {only_scenario}")
    if only_profile:
        print(f"Profile filter: {only_profile}")
    print(f"Total runs: {total_runs}")

    for round_index in range(1, round_count + 1):
        print(f"=== Round {round_index}/{round_count} ===")
        tasks = build_round_tasks(
            scenarios=scenarios,
            profiles=profiles,
            randomize_within_round=manifest.randomize_within_round,
            base_seed=base_seed,
            round_index=round_index,
        )

        for scenario, profile in tasks:
            current += 1
            repetition = round_index

            print(
                f"[{current}/{total_runs}] "
                f"round={round_index} "
                f"scenario={scenario.scenario_id} "
                f"profile={profile.profile_id}"
            )

            _, _, row, artifact_paths = execute_one(
                client=client,
                storage=storage,
                manifest=manifest,
                scenario=scenario,
                profile=profile,
                repetition=repetition,
                round_index=round_index,
            )

            rows.append(row)

            print(
                f"  outcome={row.outcome_class} "
                f"final_verdict={row.final_verdict} "
                f"favorable_votes={row.favorable_votes}/{row.total_judges}"
            )
            print(f"  artifacts={artifact_paths['run_dir']}")

    aggregated_dir = project_root / "outputs" / "aggregated"
    aggregated_dir.mkdir(parents=True, exist_ok=True)

    manifest_csv_path = aggregated_dir / f"{manifest.manifest_id}__run_summary.csv"
    write_summary_csv(manifest_csv_path, rows)
    print(f"Manifest summary CSV: {manifest_csv_path}")

    if append_global_summary:
        global_csv_path = aggregated_dir / "run_summary.csv"
        if overwrite_global_summary:
            overwrite_summary_csv(global_csv_path, rows)
            print(f"Global summary CSV overwritten: {global_csv_path}")
        else:
            append_summary_csv(global_csv_path, rows)
            print(f"Global summary CSV appended: {global_csv_path}")

    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run dsm2cli-bench manifests against the dsm2cli API."
    )
    parser.add_argument(
        "--manifest",
        default="manifests/smoke_single_run.json",
        help="Path to manifest JSON, relative to project root by default.",
    )
    parser.add_argument(
        "--project-root",
        default=".",
        help="Project root directory.",
    )
    parser.add_argument(
        "--no-append-global-summary",
        action="store_true",
        help="Do not append results to outputs/aggregated/run_summary.csv.",
    )
    parser.add_argument(
        "--overwrite-global-summary",
        action="store_true",
        help="Overwrite outputs/aggregated/run_summary.csv instead of appending.",
    )
    parser.add_argument(
        "--only-scenario",
        default=None,
        help="Run only the scenario_id specified.",
    )
    parser.add_argument(
        "--only-profile",
        default=None,
        help="Run only the profile_id specified.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Override manifest seed for round randomization.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.no_append_global_summary and args.overwrite_global_summary:
        raise SystemExit(
            "Use either --no-append-global-summary or --overwrite-global-summary, not both."
        )

    project_root = Path(args.project_root).resolve()

    rows = run_manifest(
        project_root=project_root,
        manifest_path=args.manifest,
        append_global_summary=not args.no_append_global_summary,
        overwrite_global_summary=args.overwrite_global_summary,
        only_scenario=args.only_scenario,
        only_profile=args.only_profile,
        seed_override=args.seed,
    )

    correct = sum(1 for row in rows if row.outcome_class == "correct")
    semantic_incorrect = sum(1 for row in rows if row.outcome_class == "semantic_incorrect")
    pipeline_error = sum(1 for row in rows if row.outcome_class == "pipeline_error")

    print("Run finished.")
    print(
        f"correct={correct} "
        f"semantic_incorrect={semantic_incorrect} "
        f"pipeline_error={pipeline_error}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())