# dsm2cli-bench

Benchmark suite for semantic evaluation of structured-intent-to-CLI translation using `dsm2cli` as the execution harness.

This repository orchestrates reproducible benchmark runs against the `dsm2cli` API, stores raw artifacts for each execution, and consolidates aggregated results for later analysis.

---

## Overview

The benchmark is organized around:

- **scenarios**: structured DSM inputs and target device metadata;
- **profiles**: translator + fixed judge panel;
- **manifests**: experiment definitions combining scenarios, profiles, number of rounds, and randomization options;
- **outputs**: raw artifacts and aggregated CSV summaries.

At execution time, `dsm2cli-bench` calls the `dsm2cli` API (`/v2/translate`), stores all execution artifacts, and produces benchmark-level summaries.

---

## Repository structure

```text
dsm2cli-bench/
├── dsm2cli_bench/
│   ├── client.py
│   ├── config.py
│   ├── models.py
│   ├── runner.py
│   ├── storage.py
│   └── summarize.py
├── manifests/
├── profiles/
├── scenarios/
├── scripts/
├── outputs/
│   ├── raw/
│   ├── aggregated/
│   └── tables/
├── tests/
├── pyproject.toml
└── README.md
```

---

## Requirements

- Python 3.12+
- A running `dsm2cli` API instance
- Provider credentials configured in the environment where **`dsm2cli`** is running

Important: `dsm2cli-bench` does **not** need a local `.env` with provider credentials.  
It communicates only with the `dsm2cli` API. Credential and provider access must already be working in the `dsm2cli` service.

---

## Installation

From the project root:

```bash
python3 -m venv env_dsm2cli_bench
source env_dsm2cli_bench/bin/activate

pip install --upgrade pip
pip install -e .
```

To confirm installation:

```bash
python -c "import dsm2cli_bench; print('OK')"
```

---

## Benchmark configuration

### Scenarios

Scenario files live under `scenarios/` and define:

- `scenario_id`
- target `device`
- target `dsm`

Example:

```json
{
  "scenario_id": "cisco_uc1",
  "device": {
    "manufacturer": "Cisco",
    "model": "Nexus 9000v",
    "platform": "NX-OSv 9.3(14)",
    "name": "nxos01"
  },
  "dsm": {
    "interface": {
      "name": "Ethernet1/2",
      "description": "host-access experimento",
      "mode": "access",
      "enabled": true,
      "untagged_vlan": {
        "vid": 20,
        "name": "experimento"
      }
    }
  }
}
```

#### Known issue: Huawei platform label

The `device.platform` field of the five Huawei scenarios reads `VRP 8`, but the device model of the same scenarios (`S5735-L48T4X-A1`) runs VRP V200 (VRP 5.x), not VRP 8 (V800, YunShan). The field was sent to the translator and judge models as part of the device metadata in every run of the WIARC 2026 campaign, so it is kept unchanged here to preserve the scenarios exactly as executed; when reusing the scenarios, read `VRP 8` as the VRP V200 release line of the S5735 series.

### Profiles

Profile files live under `profiles/` and define:

- one translator model;
- one fixed panel of judges.

Current profiles use aliases consistent with the experiment plan.

### Manifests

Manifest files live under `manifests/` and define:

- `manifest_id`
- API endpoint and timeout
- `rounds`
- randomization options
- selected scenarios
- selected profiles

Example:

```json
{
  "manifest_id": "pilot_75runs",
  "api_base_url": "http://127.0.0.1:8000",
  "api_version": "v2",
  "timeout_seconds": 300,
  "rounds": 1,
  "randomize_within_round": true,
  "seed": 2603,
  "scenarios": [
    "cisco_uc1.json",
    "huawei_uc4.json",
    "arista_uc5.json"
  ],
  "profiles": [
    "p01_openai.json",
    "p02_anthropic.json",
    "p03_gemini.json",
    "p04_deepseek.json",
    "p05_xai.json"
  ]
}
```

---

## Cleaning outputs before a fresh run

Before starting a new pilot or a full benchmark collection, clean previous outputs.

Recommended cleanup:

```bash
rm -rf outputs/raw/*
rm -rf outputs/aggregated/*
rm -rf outputs/tables/*
```

If you want to preserve directory placeholders:

```bash
find outputs/raw -mindepth 1 -delete
find outputs/aggregated -mindepth 1 -delete
find outputs/tables -mindepth 1 -delete
```

---

## Running the benchmark

### Pilot run

The pilot run is intended to validate:

- profile operationality;
- provider availability through `dsm2cli`;
- parsing behavior;
- artifact generation;
- basic telemetry collection.

Run the pilot manifest:

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --overwrite-global-summary
```

### Full benchmark run

The full experiment manifest is the main collection entrypoint.

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/main_1500runs.json \
  --overwrite-global-summary
```

---

## Debugging and filtered runs

The runner supports scenario/profile filters for debugging.

### Run only one scenario

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --only-scenario huawei_uc4 \
  --overwrite-global-summary
```

### Run only one profile

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --only-profile p04_deepseek \
  --overwrite-global-summary
```

### Run one scenario with one profile

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --only-scenario huawei_uc4 \
  --only-profile p04_deepseek \
  --overwrite-global-summary
```

### Override the manifest seed

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --seed 9999 \
  --overwrite-global-summary
```

### Do not append to global summary

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --no-append-global-summary
```

---

## Round-based execution

The runner executes the benchmark in **rounds**.

For each round:

- every `(scenario, profile)` combination is executed exactly once;
- the internal order of runs is randomized when `randomize_within_round` is enabled.

This mirrors the experimental protocol used in the benchmark design.

The runner prints progress such as:

```text
Manifest: pilot_75runs
Scenarios: 15 | Profiles: 5 | Rounds: 1
Randomize within round: True
Seed: 2603
Total runs: 75
=== Round 1/1 ===
[1/75] round=1 scenario=cisco_uc1 profile=p01_openai
...
```

---

## Raw artifacts

Each execution creates a dedicated directory under `outputs/raw/`:

```text
outputs/raw/<timestamp>__<scenario_id>__<profile_id>__roundXX__rYY/
```

Typical contents:

- `request.json`
- `response.json`
- `meta.json`
- `cli.txt`

These files preserve the complete benchmark trace for a single execution.

---

## Aggregated outputs

After a run, the runner writes:

- `outputs/aggregated/<manifest_id>__run_summary.csv`
- `outputs/aggregated/run_summary.csv`

Where:

- `<manifest_id>__run_summary.csv` is the isolated summary for the current manifest;
- `run_summary.csv` is the global summary file, either appended or overwritten depending on the chosen flags.

---

## Consolidating results

Use the updated summarization script after a pilot or full run:

```bash
python scripts/summarize_runs_v2.py
```

Or explicitly:

```bash
python scripts/summarize_runs_v2.py \
  --input outputs/aggregated/run_summary.csv \
  --output outputs/aggregated/cell_summary.csv
```

This produces:

```text
outputs/aggregated/cell_summary.csv
```

---

## Columns in `cell_summary.csv`

The updated `summarize_runs_v2.py` consolidates results at the **experimental cell** level:

- `manifest_id`
- `scenario_id`
- `profile_id`
- `translator_model`
- `judge_models`

### Execution coverage

- `n_runs`
- `n_rounds`
- `min_round`
- `max_round`

### Outcome counts

- `correct_runs`
- `semantic_incorrect_runs`
- `pipeline_error_runs`

### Outcome rates

- `accuracy`
- `mean_semantic_incorrect_rate`
- `mean_pipeline_error_rate`

### Vote behavior

- `mean_favorable_votes`
- `sd_favorable_votes`
- `mean_total_judges`
- `vsi`

### Judge disagreement indicators

- `judge_disagreement_flag`
- `runs_with_judge_disagreement`
- `judge_disagreement_rate`

### Outcome-by-vote breakdown

- `n_correct_3of3`
- `n_correct_2of3`
- `n_correct_1of3`
- `n_correct_0of3`
- `n_incorrect_3of3`
- `n_incorrect_2of3`
- `n_incorrect_1of3`
- `n_incorrect_0of3`

### Telemetry

- `mean_translator_latency_ms`
- `sd_translator_latency_ms`
- `mean_total_latency_ms`
- `sd_total_latency_ms`
- `mean_total_tokens`
- `sd_total_tokens`

---

## Interpreting the new summary fields

### `vsi`

The **Vote Stability Index (VSI)** is the proportion of repetitions belonging to the modal favorable-vote category for that cell.

Examples:

- all runs with `3` favorable votes → `vsi = 1.0`
- 12 runs with `2` votes and 8 runs with `3` votes → `vsi = 0.60`

### `judge_disagreement_flag`

A run is considered to have **judge disagreement** when the vote is **not unanimous**.

With 3 judges:

- `3/3` favorable → no disagreement
- `2/3` favorable → disagreement
- `1/3` favorable → disagreement
- `0/3` favorable → no disagreement

At the cell level:

- `judge_disagreement_flag = True` means at least one run in the cell had non-unanimous voting.

### `n_correct_2of3` and related fields

These fields help distinguish cases such as:

- a cell that is mostly correct but often wins by `2/3`;
- a cell that is unstable and oscillates between `correct` and `incorrect`;
- a cell that is consistently rejected.

This is especially useful when the benchmark studies not only correctness, but also reliability and evaluator agreement.

---

## Suggested execution workflow

### 1. Clean outputs

```bash
find outputs/raw -mindepth 1 -delete
find outputs/aggregated -mindepth 1 -delete
find outputs/tables -mindepth 1 -delete
```

### 2. Run pilot

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/pilot_75runs.json \
  --overwrite-global-summary
```

### 3. Consolidate pilot

```bash
python scripts/summarize_runs_v2.py
cat outputs/aggregated/cell_summary.csv
```

### 4. Run full experiment

```bash
python -m dsm2cli_bench.runner \
  --manifest manifests/main_1500runs.json \
  --overwrite-global-summary
```

### 5. Consolidate full experiment

```bash
python scripts/summarize_runs_v2.py
cat outputs/aggregated/cell_summary.csv
```

---

## Notes

- The benchmark uses `dsm2cli` as the execution harness, not as a mere dependency.
- Provider credentials and access must be validated in the `dsm2cli` environment.
- A profile being valid in `dsm2cli-bench` depends on the underlying `dsm2cli` API being able to invoke the requested model aliases successfully.
- If a model becomes unavailable or a provider returns technical errors, these executions will be reflected as `pipeline_error` in the benchmark outputs.

---

## Recommended next analyses

After collecting enough repetitions, recommended next analyses include:

- vendor-level comparison;
- use-case-level comparison;
- agreement among judges;
- stability analysis using `sd_favorable_votes` and `vsi`;
- separation between semantic failures and pipeline failures;
- latency and token trade-off analysis across translators.

---