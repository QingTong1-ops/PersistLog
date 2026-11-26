from __future__ import annotations

from scripts.check_ai_contracts import audit, specs


def test_all_ai_task_contracts_are_complete() -> None:
    task_specs = specs()
    assert len(task_specs) == 5
    results = [audit(spec) for spec in task_specs]
    assert {item.task_type for item in results} == {
        "code_review",
        "route_generation",
        "route_stage_adjustment",
        "quiz_generation",
        "quiz_feedback",
    }
    assert all(item.validators >= 1 for item in results)
    assert all(abs(item.overall_weight - 1.0) < 1e-9 for item in results)
