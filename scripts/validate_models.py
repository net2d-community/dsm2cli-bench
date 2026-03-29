#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests


# ============================================================
# Experimental plan v0.3 — frozen targets
# ============================================================

TRANSLATORS = [
    {"provider": "openai", "model": "gpt-5.4-pro-2026-03-05"},
    {"provider": "anthropic", "model": "claude-opus-4-6"},
    {"provider": "gemini", "model": "gemini-2.5-pro"},
    {"provider": "deepseek", "model": "deepseek-reasoner"},
    {"provider": "xai", "model": "grok-4.20-reasoning"},
]

JUDGES = [
    {"provider": "openai", "model": "gpt-5.4-mini-2026-03-17"},
    {"provider": "anthropic", "model": "claude-haiku-4-5-20251001"},
    {"provider": "gemini", "model": "gemini-2.5-flash-lite"},
]


# ============================================================
# Helpers
# ============================================================

def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def join_url(base: str, path: str) -> str:
    base = base.rstrip("/")
    path = path.lstrip("/")
    return f"{base}/{path}"


def truncate(text: str, max_len: int = 300) -> str:
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value


def classify_http_error(status_code: int) -> str:
    if status_code in (401, 403):
        return "auth_error"
    if status_code == 404:
        return "not_found"
    if status_code == 429:
        return "rate_limit"
    if 500 <= status_code <= 599:
        return "provider_error"
    return "http_error"


def safe_json(resp: requests.Response) -> Dict[str, Any]:
    try:
        return resp.json()
    except Exception:
        return {}


# ============================================================
# Provider configuration
# ============================================================

PROVIDER_CONFIG = {
    "openai": {
        "api_key_env": "OPENAI_API_KEY",
        "base_url_env": "OPENAI_BASE_URL",
        "default_base_url": "https://api.openai.com/v1",
    },
    "anthropic": {
        "api_key_env": "ANTHROPIC_API_KEY",
        "base_url_env": "ANTHROPIC_BASE_URL",
        "default_base_url": "https://api.anthropic.com",
    },
    "gemini": {
        "api_key_env": "GEMINI_API_KEY",
        "base_url_env": "GEMINI_BASE_URL",
        "default_base_url": "https://generativelanguage.googleapis.com",
    },
    "deepseek": {
        "api_key_env": "DEEPSEEK_API_KEY",
        "base_url_env": "DEEPSEEK_BASE_URL",
        "default_base_url": "https://api.deepseek.com/v1",
    },
    "xai": {
        "api_key_env": "XAI_API_KEY",
        "base_url_env": "XAI_BASE_URL",
        "default_base_url": "https://api.x.ai",
    },
}


def provider_api_key(provider: str) -> Optional[str]:
    cfg = PROVIDER_CONFIG[provider]
    return env(cfg["api_key_env"])


def provider_base_url(provider: str) -> str:
    cfg = PROVIDER_CONFIG[provider]
    return env(cfg["base_url_env"], cfg["default_base_url"])


# ============================================================
# Data model
# ============================================================

@dataclass
class ValidationResult:
    role: str
    provider: str
    model: str
    listed: bool
    callable: bool
    status: str
    latency_ms: Optional[int] = None
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    probe_translator: Optional[str] = None
    probe_judge: Optional[str] = None


# ============================================================
# Step 1 — model listing
# ============================================================

def list_models_openai(timeout_s: int) -> Tuple[Optional[set], Optional[str], Optional[str]]:
    api_key = provider_api_key("openai")
    if not api_key:
        return None, "auth_error", "Missing OPENAI_API_KEY"

    url = join_url(provider_base_url("openai"), "models")
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        resp = requests.get(url, headers=headers, timeout=timeout_s)
    except Exception as exc:
        return None, "transport_error", str(exc)

    if resp.status_code != 200:
        return None, classify_http_error(resp.status_code), truncate(resp.text)

    data = safe_json(resp)
    items = data.get("data", [])
    model_ids = {item.get("id") for item in items if isinstance(item, dict) and item.get("id")}
    return model_ids, None, None


def list_models_anthropic(timeout_s: int) -> Tuple[Optional[set], Optional[str], Optional[str]]:
    api_key = provider_api_key("anthropic")
    if not api_key:
        return None, "auth_error", "Missing ANTHROPIC_API_KEY"

    url = join_url(provider_base_url("anthropic"), "v1/models")
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }

    try:
        resp = requests.get(url, headers=headers, timeout=timeout_s)
    except Exception as exc:
        return None, "transport_error", str(exc)

    if resp.status_code != 200:
        return None, classify_http_error(resp.status_code), truncate(resp.text)

    data = safe_json(resp)
    items = data.get("data", [])
    model_ids = {item.get("id") for item in items if isinstance(item, dict) and item.get("id")}
    return model_ids, None, None


def list_models_gemini(timeout_s: int) -> Tuple[Optional[set], Optional[str], Optional[str]]:
    api_key = provider_api_key("gemini")
    if not api_key:
        return None, "auth_error", "Missing GEMINI_API_KEY"

    base = provider_base_url("gemini").rstrip("/")
    url = f"{base}/v1beta/models?key={api_key}"

    try:
        resp = requests.get(url, timeout=timeout_s)
    except Exception as exc:
        return None, "transport_error", str(exc)

    if resp.status_code != 200:
        return None, classify_http_error(resp.status_code), truncate(resp.text)

    data = safe_json(resp)
    items = data.get("models", [])
    names = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if isinstance(name, str) and name.startswith("models/"):
            names.add(name.split("/", 1)[1])
        elif isinstance(name, str):
            names.add(name)
    return names, None, None


def list_models_deepseek(timeout_s: int) -> Tuple[Optional[set], Optional[str], Optional[str]]:
    api_key = provider_api_key("deepseek")
    if not api_key:
        return None, "auth_error", "Missing DEEPSEEK_API_KEY"

    url = join_url(provider_base_url("deepseek"), "models")
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        resp = requests.get(url, headers=headers, timeout=timeout_s)
    except Exception as exc:
        return None, "transport_error", str(exc)

    if resp.status_code != 200:
        return None, classify_http_error(resp.status_code), truncate(resp.text)

    data = safe_json(resp)
    items = data.get("data", [])
    model_ids = {item.get("id") for item in items if isinstance(item, dict) and item.get("id")}
    return model_ids, None, None


def list_models_xai(timeout_s: int) -> Tuple[Optional[set], Optional[str], Optional[str]]:
    api_key = provider_api_key("xai")
    if not api_key:
        return None, "auth_error", "Missing XAI_API_KEY"

    base = provider_base_url("xai").rstrip("/")
    if base.endswith("/v1"):
        url = join_url(base, "models")
    else:
        url = join_url(base, "v1/models")

    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        resp = requests.get(url, headers=headers, timeout=timeout_s)
    except Exception as exc:
        return None, "transport_error", str(exc)

    if resp.status_code != 200:
        return None, classify_http_error(resp.status_code), truncate(resp.text)

    data = safe_json(resp)
    items = data.get("data", [])
    model_ids = {item.get("id") for item in items if isinstance(item, dict) and item.get("id")}
    return model_ids, None, None


LISTERS = {
    "openai": list_models_openai,
    "anthropic": list_models_anthropic,
    "gemini": list_models_gemini,
    "deepseek": list_models_deepseek,
    "xai": list_models_xai,
}


def collect_listing_status(timeout_s: int) -> Dict[str, Dict[str, Any]]:
    providers = ["openai", "anthropic", "gemini", "deepseek", "xai"]
    status: Dict[str, Dict[str, Any]] = {}

    for provider in providers:
        model_ids, error_type, error_message = LISTERS[provider](timeout_s)
        status[provider] = {
            "models": model_ids,
            "error_type": error_type,
            "error_message": error_message,
        }

    return status


# ============================================================
# Step 2 — callability through dsm2cli /v2/translate
# ============================================================

def probe_dsm_payload(
    *,
    translator_provider: str,
    translator_model: str,
    judges: List[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "device": {
            "manufacturer": "Cisco",
            "model": "Nexus 9000v",
            "platform": "NX-OSv 9.3(14)",
            "name": "nxos01",
        },
        "dsm": {
            "interface": {
                "name": "Ethernet1/2",
                "description": "probe availability",
                "mode": "access",
                "enabled": True,
                "untagged_vlan": {
                    "vid": 20,
                    "name": "probe",
                },
            }
        },
        "translator": {
            "role": "translator",
            "provider": translator_provider,
            "model": translator_model,
            "params": {"temperature": 0.0},
        },
        "judges": judges,
    }


def call_dsm2cli_translate(
    *,
    dsm2cli_base_url: str,
    payload: Dict[str, Any],
    timeout_s: int,
) -> Tuple[bool, Optional[int], Optional[Dict[str, Any]], Optional[str], Optional[str]]:
    url = join_url(dsm2cli_base_url.rstrip("/"), "v2/translate")

    start = time.perf_counter()
    try:
        resp = requests.post(url, json=payload, timeout=timeout_s)
    except Exception as exc:
        return False, None, None, "transport_error", str(exc)
    latency_ms = int((time.perf_counter() - start) * 1000)

    if resp.status_code != 200:
        return False, latency_ms, None, classify_http_error(resp.status_code), truncate(resp.text)

    try:
        data = resp.json()
    except Exception as exc:
        return False, latency_ms, None, "invalid_output", str(exc)

    return True, latency_ms, data, None, None


def translator_callable_from_response(data: Dict[str, Any], target_model: str) -> bool:
    run = data.get("run", {})
    translation = data.get("translation", {})
    pipeline_error = data.get("summary", {}).get("pipeline_error", False)

    return (
        isinstance(run, dict)
        and run.get("translator_model") == target_model
        and isinstance(translation, dict)
        and translation.get("status") == "success"
        and pipeline_error is False
    )


def judge_callable_from_response(data: Dict[str, Any], target_model: str) -> bool:
    votes = data.get("judging", {}).get("votes", [])
    if not isinstance(votes, list):
        return False

    for vote in votes:
        if not isinstance(vote, dict):
            continue
        if vote.get("judge_model") != target_model:
            continue
        if vote.get("error") is None and vote.get("verdict") is not None:
            return True

    return False


# ============================================================
# Validation orchestration
# ============================================================

def initial_results_with_listing(
    *,
    role: str,
    targets: List[Dict[str, str]],
    listing_status: Dict[str, Dict[str, Any]],
) -> List[ValidationResult]:
    results: List[ValidationResult] = []

    for item in targets:
        provider = item["provider"]
        model = item["model"]
        provider_listing = listing_status[provider]
        models = provider_listing["models"]

        if models is None:
            results.append(
                ValidationResult(
                    role=role,
                    provider=provider,
                    model=model,
                    listed=False,
                    callable=False,
                    status=provider_listing["error_type"] or "list_error",
                    error_type=provider_listing["error_type"],
                    error_message=provider_listing["error_message"],
                )
            )
            continue

        listed = model in models
        status = "not_listed"
        if listed:
            status = "listed_but_not_callable"

        results.append(
            ValidationResult(
                role=role,
                provider=provider,
                model=model,
                listed=listed,
                callable=False,
                status=status,
            )
        )

    return results


def find_result(results: List[ValidationResult], provider: str, model: str) -> ValidationResult:
    for result in results:
        if result.provider == provider and result.model == model:
            return result
    raise KeyError(f"Result not found for {provider}:{model}")


def listed_judge_candidates(judge_results: List[ValidationResult]) -> List[ValidationResult]:
    return [r for r in judge_results if r.listed]


def callable_translator_candidates(translator_results: List[ValidationResult]) -> List[ValidationResult]:
    return [r for r in translator_results if r.callable]


def probe_translators_via_dsm2cli(
    *,
    dsm2cli_base_url: str,
    translator_results: List[ValidationResult],
    judge_results: List[ValidationResult],
    timeout_s: int,
) -> None:
    judge_candidates = listed_judge_candidates(judge_results)

    for result in translator_results:
        if not result.listed:
            continue

        if not judge_candidates:
            result.status = "listed_but_not_callable"
            result.error_type = "probe_dependency_unavailable"
            result.error_message = "No listed judge model available for translator probe."
            continue

        last_error_type = None
        last_error_message = None

        for judge in judge_candidates:
            payload = probe_dsm_payload(
                translator_provider=result.provider,
                translator_model=result.model,
                judges=[
                    {
                        "role": "judge_probe",
                        "provider": judge.provider,
                        "model": judge.model,
                        "params": {"temperature": 0.0},
                    }
                ],
            )

            ok, latency_ms, data, error_type, error_message = call_dsm2cli_translate(
                dsm2cli_base_url=dsm2cli_base_url,
                payload=payload,
                timeout_s=timeout_s,
            )

            if ok and data and translator_callable_from_response(data, result.model):
                result.callable = True
                result.status = "listed_and_callable"
                result.latency_ms = latency_ms
                result.probe_judge = f"{judge.provider}:{judge.model}"
                result.error_type = None
                result.error_message = None
                break

            last_error_type = error_type
            if data and error_message is None:
                last_error_message = truncate(json.dumps(data))
            else:
                last_error_message = error_message

        if not result.callable:
            result.status = "listed_but_not_callable"
            result.error_type = last_error_type or "dsm2cli_probe_failed"
            result.error_message = last_error_message


def probe_judges_via_dsm2cli(
    *,
    dsm2cli_base_url: str,
    translator_results: List[ValidationResult],
    judge_results: List[ValidationResult],
    timeout_s: int,
) -> None:
    translator_candidates = callable_translator_candidates(translator_results)

    for result in judge_results:
        if not result.listed:
            continue

        if not translator_candidates:
            result.status = "listed_but_not_callable"
            result.error_type = "probe_dependency_unavailable"
            result.error_message = "No callable translator model available for judge probe."
            continue

        last_error_type = None
        last_error_message = None

        for translator in translator_candidates:
            payload = probe_dsm_payload(
                translator_provider=translator.provider,
                translator_model=translator.model,
                judges=[
                    {
                        "role": "judge_probe",
                        "provider": result.provider,
                        "model": result.model,
                        "params": {"temperature": 0.0},
                    }
                ],
            )

            ok, latency_ms, data, error_type, error_message = call_dsm2cli_translate(
                dsm2cli_base_url=dsm2cli_base_url,
                payload=payload,
                timeout_s=timeout_s,
            )

            if ok and data and judge_callable_from_response(data, result.model):
                result.callable = True
                result.status = "listed_and_callable"
                result.latency_ms = latency_ms
                result.probe_translator = f"{translator.provider}:{translator.model}"
                result.error_type = None
                result.error_message = None
                break

            last_error_type = error_type
            if data and error_message is None:
                last_error_message = truncate(json.dumps(data))
            else:
                last_error_message = error_message

        if not result.callable:
            result.status = "listed_but_not_callable"
            result.error_type = last_error_type or "dsm2cli_probe_failed"
            result.error_message = last_error_message


# ============================================================
# Output
# ============================================================

def write_json(path: Path, payload: Dict[str, Any]) -> Path:
    ensure_parent(path)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def write_csv(path: Path, results: List[ValidationResult]) -> Path:
    ensure_parent(path)
    rows = [asdict(item) for item in results]
    if not rows:
        path.write_text("", encoding="utf-8")
        return path

    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return path


# ============================================================
# CLI
# ============================================================

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate operational availability of frozen benchmark models."
    )
    parser.add_argument(
        "--dsm2cli-base-url",
        default="http://127.0.0.1:8000",
        help="Base URL of the dsm2cli API.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Timeout in seconds for listing and probe calls.",
    )
    parser.add_argument(
        "--out-json",
        default="outputs/aggregated/model_availability.json",
        help="Output JSON path.",
    )
    parser.add_argument(
        "--out-csv",
        default="outputs/aggregated/model_availability.csv",
        help="Output CSV path.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()

    checked_at = utc_now_iso()
    listing_status = collect_listing_status(timeout_s=args.timeout)

    translator_results = initial_results_with_listing(
        role="translator",
        targets=TRANSLATORS,
        listing_status=listing_status,
    )
    judge_results = initial_results_with_listing(
        role="judge",
        targets=JUDGES,
        listing_status=listing_status,
    )

    probe_translators_via_dsm2cli(
        dsm2cli_base_url=args.dsm2cli_base_url,
        translator_results=translator_results,
        judge_results=judge_results,
        timeout_s=args.timeout,
    )

    probe_judges_via_dsm2cli(
        dsm2cli_base_url=args.dsm2cli_base_url,
        translator_results=translator_results,
        judge_results=judge_results,
        timeout_s=args.timeout,
    )

    results = translator_results + judge_results

    payload = {
        "checked_at": checked_at,
        "dsm2cli_base_url": args.dsm2cli_base_url,
        "results": [asdict(item) for item in results],
    }

    json_path = write_json(Path(args.out_json), payload)
    csv_path = write_csv(Path(args.out_csv), results)

    ok = sum(1 for item in results if item.status == "listed_and_callable")
    total = len(results)

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    print()
    print(f"listed_and_callable={ok}/{total}")
    print(f"json={json_path}")
    print(f"csv={csv_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())