from __future__ import annotations

import json
import re
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Dict, Optional


JsonDict = Dict[str, Any]


def _json_default(value: Any) -> Any:
    """
    Safe JSON serializer fallback for common Python objects.
    """
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _slugify(value: str) -> str:
    """
    Convert an arbitrary string into a filesystem-friendly slug.
    """
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9._-]+", "_", value)
    value = re.sub(r"_+", "_", value)
    return value.strip("_") or "run"


class ArtifactStorage:
    """
    Persist raw benchmark artifacts to disk.

    This storage layer is intentionally suite-side. It does not assume any internal
    persistence behavior from dsm2cli. The benchmark suite decides what to store,
    where to store it, and how to organize run directories.
    """

    def __init__(self, base_dir: Path | str) -> None:
        self.base_dir = Path(base_dir)

    def ensure_base_dir(self) -> Path:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        return self.base_dir

    def run_dir(self, run_name: str) -> Path:
        """
        Return the path for a single run directory, creating it if necessary.
        """
        self.ensure_base_dir()
        path = self.base_dir / _slugify(run_name)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def write_json(self, path: Path, payload: Any) -> Path:
        """
        Write a JSON file with UTF-8 encoding and indentation.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=_json_default) + "\n",
            encoding="utf-8",
        )
        return path

    def write_text(self, path: Path, content: str) -> Path:
        """
        Write a plain-text file with UTF-8 encoding.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def save_run(
        self,
        run_name: str,
        request_payload: JsonDict,
        response_payload: JsonDict,
        meta: Optional[JsonDict] = None,
    ) -> JsonDict:
        """
        Persist the standard artifact set for a single run.

        Files written:
        - request.json
        - response.json
        - meta.json (optional)
        - cli.txt (optional, extracted from response if available)

        Returns a dictionary with the written paths.
        """
        run_path = self.run_dir(run_name)

        request_path = self.write_json(run_path / "request.json", request_payload)
        response_path = self.write_json(run_path / "response.json", response_payload)

        meta_path = None
        if meta is not None:
            meta_path = self.write_json(run_path / "meta.json", meta)

        cli_path = None
        cli_lines = (
            response_payload.get("translation", {}).get("cli_lines", [])
            if isinstance(response_payload, dict)
            else []
        )
        if cli_lines:
            cli_text = "\n".join(cli_lines) + "\n"
            cli_path = self.write_text(run_path / "cli.txt", cli_text)

        return {
            "run_dir": str(run_path),
            "request_path": str(request_path),
            "response_path": str(response_path),
            "meta_path": str(meta_path) if meta_path else None,
            "cli_path": str(cli_path) if cli_path else None,
        }