from typing import Literal

from pydantic import Field

from app.schemas.domain import Input


class ModelDraft(Input):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[\w .:/-]+$")
    provider: Literal["openai", "gemini"]
    model: str = Field(min_length=1, max_length=100, pattern=r"^[\w./:-]+$")
    input_price: int = Field(ge=0, le=1000000000, description="USD microdollars per million tokens")
    output_price: int = Field(ge=0, le=1000000000)
    enabled: bool = True


class GatewaySettings(Input):
    default: str = Field(max_length=100)
    fallbacks: list[str] = Field(default_factory=list, max_length=8)
    retries: int = Field(1, ge=0, le=3)
    delay: float = Field(0.5, ge=0, le=10)
    timeout: int = Field(30, ge=1, le=90)
    budget_micros: int = Field(10000000, ge=0, le=10000000000)
    confirm_expensive: bool = False


class IndexDraft(Input):
    grant_id: int = Field(ge=1)
    repair: bool = False


class Question(Input):
    text: str = Field(min_length=1, max_length=2000)
    grant_id: int | None = Field(None, ge=1)


class RunDraft(Input):
    kind: Literal["meeting", "presentation", "email", "workflow"]
    text: str = Field(min_length=1, max_length=50000)
    parent_id: int | None = Field(None, ge=1)
    simulate: bool = False


class RuleDraft(Input):
    dry_run: bool = False
    task_create: Literal["deny", "approval", "allow"] = "approval"
    event_create: Literal["deny", "approval", "allow"] = "approval"
    redact: bool = True


class TaskProposal(Input):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field("", max_length=2000)


class Decision(Input):
    approve: bool


class WorkflowStep(Input):
    kind: Literal["text", "task", "approval", "repeat", "condition", "subworkflow"]
    value: str = Field(min_length=1, max_length=2000)
    count: int = Field(1, ge=1, le=10)
    condition: str = Field("", max_length=200)


class WorkflowDraft(Input):
    title: str = Field(min_length=1, max_length=160)
    steps: list[WorkflowStep] = Field(min_length=1, max_length=30)
    expected_version: int = Field(0, ge=0)


class CustomAssistant(Input):
    name: str = Field(min_length=1, max_length=80)
    instructions: str = Field(min_length=1, max_length=4000)
    keywords: list[str] = Field(default_factory=list, max_length=20)


class RouteCorrection(Input):
    text: str = Field(min_length=1, max_length=2000)
    assistant: str = Field(min_length=1, max_length=80)


class QualityCase(Input):
    question: str = Field(min_length=1, max_length=2000)
    expected: str = Field(min_length=1, max_length=200)


class EraseConfirmation(Input):
    confirmation: Literal["ERASE LOCAL DATA"]
