from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, NotRequired, TypedDict

from .primitives import TsMs


# ---- Frozen external response schema (200-only) ----

DependencyState = Literal["pending", "missing", "timeout", "failed"]


class DependencyCheck(TypedDict):
    ok: bool
    version: str | None
    message: str | None
    actions: list[str]
    state: NotRequired[DependencyState]


class HealthResponse(TypedDict):
    status: Literal["ok", "degraded"]
    ready: bool
    tsMs: TsMs
    dependencies: dict[str, DependencyCheck]


# ---- Internal helpers to keep payload stable & camelCase ----


@dataclass(frozen=True, slots=True)
class DependencyProbe:
    ok: bool
    version: str | None = None
    message: str | None = None
    actions: list[str] = field(default_factory=list)
    state: DependencyState | None = None

    def to_payload(self) -> DependencyCheck:
        payload: DependencyCheck = {
            "ok": self.ok,
            "version": self.version,
            "message": self.message,
            "actions": list(self.actions),
        }
        if self.state is not None:
            payload["state"] = self.state
        return payload
