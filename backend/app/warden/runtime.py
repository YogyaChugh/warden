from typing import Protocol
from uuid import UUID

from app.contracts import Plan
from app.warden.schemas import (
    Decision,
    Intervention,
    PlanVerdict,
    RunSummary,
    StepContext,
    StepResult,
)


class WardenRuntime(Protocol):
    async def file_plan(self, run_id: UUID, agent_id: UUID, plan: Plan) -> PlanVerdict: ...

    async def before_step(self, ctx: StepContext) -> Decision:
        """May raise BudgetExceeded."""
        ...

    async def after_step(self, ctx: StepContext, result: StepResult) -> list[Intervention]: ...

    async def finish(self, run_id: UUID) -> RunSummary: ...
