"""Development pilot and full-experiment schemas, separate from frozen TestCase datasets."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aura.schemas import HistoryTurn, ResponseCheck, Scope, StateField, StateItem, StateOperation, ToolName


class MemoryPair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: StateField
    value: str = Field(min_length=1)


class PersistentPair(MemoryPair):
    scope: Scope = Scope.long_term


class PilotTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1)
    checks: list[ResponseCheck] = Field(default_factory=list)
    expected_tool: ToolName = ToolName.direct_answer
    expected_operations: list[StateOperation] | None = None
    # None means unscored; [] explicitly expects no memory/state.
    expected_memory: list[MemoryPair] | None = None
    expected_persistent_state: list[PersistentPair] | None = None


class _BaseScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    category: str = Field(min_length=1)
    initial_state: list[StateItem] = Field(default_factory=list)
    history: list[HistoryTurn] = Field(default_factory=list)
    turns: list[PilotTurn] = Field(min_length=1)


class PilotScenario(_BaseScenario):
    split: Literal["dev"] = "dev"


class ExperimentScenario(_BaseScenario):
    split: Literal["dev", "heldout"]
