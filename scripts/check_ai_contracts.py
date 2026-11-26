from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.harness import AITaskSpec  # noqa: E402
from app.ai.tasks.code_review import build_code_review_spec  # noqa: E402
from app.ai.tasks.quiz import (  # noqa: E402
    build_quiz_feedback_spec,
    build_quiz_generation_spec,
)
from app.ai.tasks.route_generation import (  # noqa: E402
    build_route_generation_spec,
    build_stage_adjustment_spec,
)
from pydantic import BaseModel  # noqa: E402

EXPECTED_SCOPES = {
    "code_review": "ai_code_review",
    "route_generation": "ai_route_generation",
    "route_stage_adjustment": "ai_route_generation",
    "quiz_generation": "ai_quiz_feedback",
    "quiz_feedback": "ai_quiz_feedback",
}


@dataclass(frozen=True)
class ContractResult:
    task_type: str
    prompt_version: str
    consent_scope: str
    schema: str
    validators: int
    overall_weight: float


def specs() -> list[AITaskSpec]:
    return [
        build_code_review_spec(),
        build_route_generation_spec(),
        build_stage_adjustment_spec(),
        build_quiz_generation_spec(),
        build_quiz_feedback_spec(),
    ]


def audit(spec: AITaskSpec) -> ContractResult:
    errors: list[str] = []
    if not spec.task_type:
        errors.append("task_type 为空")
    if not spec.prompt_version:
        errors.append("prompt_version 为空")
    if not spec.schema_version:
        errors.append("schema_version 为空")
    if not issubclass(spec.response_model, BaseModel):
        errors.append("response_model 不是 Pydantic 模型")
    if not spec.validators:
        errors.append("缺少任务级 validator")
    expected = EXPECTED_SCOPES.get(spec.task_type)
    if expected and spec.consent_scope != expected:
        errors.append(
            f"consent_scope={spec.consent_scope}，预期 {expected}"
        )
    weight = sum(weight for _, weight in spec.quality_policy.weights)
    if abs(weight - 1.0) > 1e-9:
        errors.append(f"质量权重和={weight}，必须为 1")
    if not (
        0
        <= spec.quality_policy.review_threshold
        <= spec.quality_policy.accept_threshold
        <= 1
    ):
        errors.append("质量阈值顺序错误")
    if spec.max_retries < 0 or spec.max_retries > 2:
        errors.append("max_retries 必须在 0–2")
    if spec.timeout_seconds <= 0:
        errors.append("timeout_seconds 必须为正")
    if "json" not in spec.system_prompt.lower():
        errors.append("system_prompt 未明确 JSON")
    if errors:
        raise ValueError(f"{spec.task_type}: " + "; ".join(errors))
    return ContractResult(
        task_type=spec.task_type,
        prompt_version=spec.prompt_version,
        consent_scope=spec.consent_scope,
        schema=spec.response_model.__name__,
        validators=len(spec.validators),
        overall_weight=weight,
    )


def main() -> int:
    try:
        results = [audit(spec) for spec in specs()]
    except ValueError as exc:
        print(f"AI contract check failed: {exc}")
        return 1
    for result in results:
        print(
            f"{result.task_type:24} schema={result.schema:22} "
            f"validators={result.validators} scope={result.consent_scope} "
            f"prompt={result.prompt_version}"
        )
    print(f"OK: {len(results)} task contracts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
