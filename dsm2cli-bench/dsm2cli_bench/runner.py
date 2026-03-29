from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .client import Dsm2CliBenchClient


JsonDict = Dict[str, Any]


@dataclass
class BenchmarkRunResult:
    """
    Minimal in-memory representation of a single benchmark execution.

    The suite may later persist richer metadata in files or aggregation outputs.
    """

    started_at: str
    finished_at: str
    request_payload: JsonDict
    response_payload: JsonDict


@dataclass
class BenchmarkRunner:
    """
    Orchestrates calls to the dsm2cli API for benchmark execution.

    This class intentionally does not embed benchmark semantics such as:
    - campaign IDs,
    - rounds,
    - repetitions,
    - use-case labels.

    Those concepts belong to manifests and higher-level orchestration logic.
    """

    client: Dsm2CliBenchClient
    output_dir: Optional[Path] = None

    def run_once(self, payload: JsonDict) -> BenchmarkRunResult:
        """
        Execute a single request against dsm2cli and return the captured result.
        """
        started_at = datetime.now(timezone.utc).isoformat()
        response = self.client.translate(payload)
        finished_at = datetime.now(timezone.utc).isoformat()

        return BenchmarkRunResult(
            started_at=started_at,
            finished_at=finished_at,
            request_payload=payload,
            response_payload=response,
        )

    def run_many(self, payloads: Iterable[JsonDict]) -> List[BenchmarkRunResult]:
        """
        Execute multiple requests sequentially.

        Future extensions may add:
        - retries at the suite level,
        - randomized order,
        - progress reporting,
        - persistence hooks,
        - concurrency controls.
        """
        results: List[BenchmarkRunResult] = []
        for payload in payloads:
            results.append(self.run_once(payload))
        return results

    def ensure_output_dir(self) -> Optional[Path]:
        """
        Ensure that the configured output directory exists.
        """
        if self.output_dir is None:
            return None
        self.output_dir.mkdir(parents=True, exist_ok=True)
        return self.output_dir