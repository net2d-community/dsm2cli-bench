from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

JsonDict = Dict[str, Any]


@dataclass(slots=True)
class ModelSpec:
    role: str
    provider: str
    model: str
    params: JsonDict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: JsonDict) -> "ModelSpec":
        return cls(
            role=data["role"],
            provider=data["provider"],
            model=data["model"],
            params=data.get("params", {}),
        )

    def to_dict(self) -> JsonDict:
        return asdict(self)


@dataclass(slots=True)
class ScenarioSpec:
    scenario_id: str
    device: JsonDict
    dsm: JsonDict

    @classmethod
    def from_dict(cls, data: JsonDict) -> "ScenarioSpec":
        return cls(
            scenario_id=data["scenario_id"],
            device=data["device"],
            dsm=data["dsm"],
        )

    @classmethod
    def from_path(cls, path: str | Path) -> "ScenarioSpec":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)

    def to_dict(self) -> JsonDict:
        return asdict(self)


@dataclass(slots=True)
class ProfileSpec:
    profile_id: str
    translator: ModelSpec
    judges: List[ModelSpec]

    @classmethod
    def from_dict(cls, data: JsonDict) -> "ProfileSpec":
        return cls(
            profile_id=data["profile_id"],
            translator=ModelSpec.from_dict(data["translator"]),
            judges=[ModelSpec.from_dict(item) for item in data.get("judges", [])],
        )

    @classmethod
    def from_path(cls, path: str | Path) -> "ProfileSpec":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)

    def to_request_payload(self, scenario: ScenarioSpec) -> JsonDict:
        return {
            "device": scenario.device,
            "dsm": scenario.dsm,
            "translator": self.translator.to_dict(),
            "judges": [judge.to_dict() for judge in self.judges],
        }

    def to_dict(self) -> JsonDict:
        return {
            "profile_id": self.profile_id,
            "translator": self.translator.to_dict(),
            "judges": [judge.to_dict() for judge in self.judges],
        }


@dataclass(slots=True)
class ManifestSpec:
    manifest_id: str
    api_base_url: str = "http://127.0.0.1:8000"
    api_version: str = "v2"
    timeout_seconds: int = 300
    rounds: Optional[int] = None
    repetitions: int = 1
    randomize_within_round: bool = True
    seed: Optional[int] = None
    scenarios: List[str] = field(default_factory=list)
    profiles: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: JsonDict) -> "ManifestSpec":
        return cls(
            manifest_id=data["manifest_id"],
            api_base_url=data.get("api_base_url", "http://127.0.0.1:8000"),
            api_version=data.get("api_version", "v2"),
            timeout_seconds=int(data.get("timeout_seconds", 300)),
            rounds=int(data["rounds"]) if data.get("rounds") is not None else None,
            repetitions=int(data.get("repetitions", 1)),
            randomize_within_round=bool(data.get("randomize_within_round", True)),
            seed=int(data["seed"]) if data.get("seed") is not None else None,
            scenarios=list(data.get("scenarios", [])),
            profiles=list(data.get("profiles", [])),
        )

    @classmethod
    def from_path(cls, path: str | Path) -> "ManifestSpec":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)

    @property
    def round_count(self) -> int:
        if self.rounds is not None:
            return self.rounds
        return self.repetitions

    def to_dict(self) -> JsonDict:
        return asdict(self)


@dataclass(slots=True)
class RunMeta:
    manifest_id: str
    scenario_id: str
    profile_id: str
    repetition: int
    round: int
    run_name: str
    started_at: str
    finished_at: str
    api_base_url: str
    api_version: str

    def to_dict(self) -> JsonDict:
        return asdict(self)


@dataclass(slots=True)
class RunSummaryRow:
    manifest_id: str
    scenario_id: str
    profile_id: str
    repetition: int
    round: int
    run_name: str
    schema_version: str | None
    run_id: str | None
    request_id: str | None
    api_version: str | None
    translator_model: str | None
    judge_models: str
    translation_status: str | None
    total_judges: int
    favorable_votes: int
    final_verdict: str | None
    final_outcome: str | None
    outcome_class: str
    semantic_failure_set: str
    semantic_primary_category: str | None
    pipeline_error: bool
    pipeline_error_type: str | None
    majority_threshold: int | None
    correct_votes: int
    incorrect_votes: int
    translator_latency_ms: int | None
    total_latency_ms: int | None
    total_tokens: int | None

    def to_dict(self) -> JsonDict:
        return asdict(self)