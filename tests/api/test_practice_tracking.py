from __future__ import annotations

from app.services import code_review_service
from fastapi.testclient import TestClient

from tests.api.test_auth import auth_header, register
from tests.api.test_code_review import (
    _FailingProvider,
    _fake_provider,
    _review_payload,
)
from tests.api.test_planning import prepare_route
from tests.api.test_practice import _grant_code_consent, _payload


def _submit(client: TestClient, token: str, **overrides: object) -> dict:
    response = client.post(
        "/api/v1/practice/submissions",
        headers=auth_header(token),
        json=_payload(**overrides),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_improvements_are_materialized_and_can_be_completed(
    client: TestClient, monkeypatch
) -> None:
    _fake_provider(monkeypatch, _review_payload())
    body = register(client, email="tracking-improvement@example.com")
    token = body["access_token"]
    _grant_code_consent(client, token)
    first = _submit(client, token)
    assert first["review_status"] == "succeeded"

    listing = client.get(
        "/api/v1/practice/improvements",
        headers=auth_header(token),
    )
    assert listing.status_code == 200, listing.text
    items = listing.json()["items"]
    assert listing.json()["total"] == 1
    improvement = items[0]
    assert improvement["status"] == "open"
    assert improvement["version"] == 1
    assert improvement["title"] == "补齐边界"
    assert improvement["submission_id"] == first["id"]
    assert improvement["evidence"][0]["quote"] == "def two_sum"

    detail = client.get(
        f"/api/v1/practice/evaluations/{first['latest_evaluation_id']}",
        headers=auth_header(token),
    )
    assert detail.status_code == 200
    assert detail.json()["improvements"][0]["id"] == improvement["id"]
    assert detail.json()["followups"][0]["id"]

    second = _submit(
        client,
        token,
        source_submission_id=first["id"],
        improvement_ids=[improvement["id"]],
    )
    assert second["source_submission_id"] == first["id"]
    linked = client.get(
        "/api/v1/practice/improvements?status=all",
        headers=auth_header(token),
    )
    linked_item = next(
        item
        for item in linked.json()["items"]
        if item["id"] == improvement["id"]
    )
    assert linked_item["linked_submission_id"] == second["id"]

    completed = client.patch(
        f"/api/v1/practice/improvements/{improvement['id']}",
        headers=auth_header(token),
        json={"version": 1, "status": "completed"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    assert completed.json()["version"] == 2
    assert completed.json()["completed_at"]
    assert completed.json()["linked_submission_id"] == second["id"]

    stale = client.patch(
        f"/api/v1/practice/improvements/{improvement['id']}",
        headers=auth_header(token),
        json={"version": 1, "status": "open"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"

    invalid_link = client.patch(
        f"/api/v1/practice/improvements/{improvement['id']}",
        headers=auth_header(token),
        json={
            "version": 2,
            "status": "completed",
            "linked_submission_id": first["id"],
        },
    )
    assert invalid_link.status_code == 422
    assert invalid_link.json()["error"]["code"] == "INVALID_LINKED_SUBMISSION"

    overview = client.get(
        "/api/v1/practice/overview",
        headers=auth_header(token),
    )
    assert overview.status_code == 200
    stats = overview.json()["stats"]
    assert stats["improvement_total"] == 2
    assert stats["improvement_completed"] == 1
    assert stats["pending_improvement_count"] == 1
    assert stats["improvement_completion_rate"] == 0.5


def test_followup_answer_is_versioned_and_isolated_by_evaluation(
    client: TestClient, monkeypatch
) -> None:
    _fake_provider(monkeypatch, _review_payload())
    body = register(client, email="tracking-followup@example.com")
    token = body["access_token"]
    _grant_code_consent(client, token)
    first = _submit(client, token)

    followups = client.get(
        f"/api/v1/practice/evaluations/{first['latest_evaluation_id']}/followups",
        headers=auth_header(token),
    )
    assert followups.status_code == 200
    item = followups.json()[0]
    assert item["answer"] is None
    assert item["version"] == 1

    answered = client.post(
        f"/api/v1/practice/followups/{item['id']}/answer",
        headers=auth_header(token),
        json={"answer": "空数组时返回空列表。", "version": 1},
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["answer"] == "空数组时返回空列表。"
    assert answered.json()["version"] == 2
    assert answered.json()["answered_at"]

    stale = client.post(
        f"/api/v1/practice/followups/{item['id']}/answer",
        headers=auth_header(token),
        json={"answer": "覆盖", "version": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"

    retried = client.post(
        f"/api/v1/practice/submissions/{first['id']}/evaluations",
        headers=auth_header(token),
    )
    assert retried.status_code == 202, retried.text
    new_evaluation_id = retried.json()["evaluation_id"]
    new_followups = client.get(
        f"/api/v1/practice/evaluations/{new_evaluation_id}/followups",
        headers=auth_header(token),
    )
    assert new_followups.status_code == 200
    assert new_followups.json()[0]["answer"] is None

    old_followups = client.get(
        f"/api/v1/practice/evaluations/{first['latest_evaluation_id']}/followups",
        headers=auth_header(token),
    )
    assert old_followups.json()[0]["answer"] == "空数组时返回空列表。"

    overview = client.get(
        "/api/v1/practice/overview",
        headers=auth_header(token),
    )
    assert overview.json()["stats"]["improvement_total"] == 1
    current_improvements = client.get(
        "/api/v1/practice/improvements?status=all",
        headers=auth_header(token),
    )
    assert current_improvements.json()["total"] == 1


def test_overview_and_trends_share_statistics(
    client: TestClient, monkeypatch
) -> None:
    _fake_provider(monkeypatch, _review_payload())
    body = register(client, email="tracking-stats@example.com")
    token = body["access_token"]
    _grant_code_consent(client, token)
    _submit(client, token)
    _submit(client, token)

    overview = client.get(
        "/api/v1/practice/overview?days=30",
        headers=auth_header(token),
    )
    assert overview.status_code == 200, overview.text
    stats = overview.json()["stats"]
    assert stats["submission_count"] == 2
    assert stats["scored_submission_count"] == 2
    assert stats["average_score"] == 69.0
    assert stats["highest_score"] == 69
    assert stats["self_test_pass_rate"] == 1.0
    assert stats["improvement_total"] == 2
    assert stats["improvement_completed"] == 0
    assert stats["pending_improvement_count"] == 2
    assert len(overview.json()["recent_submissions"]) == 2

    trends = client.get(
        "/api/v1/dashboard/code-trends?days=7",
        headers=auth_header(token),
    )
    assert trends.status_code == 200, trends.text
    data = trends.json()
    assert data["submission_count"] == 2
    assert data["scored_submission_count"] == 2
    assert data["average_score"] == 69.0
    assert data["highest_score"] == 69
    assert data["self_test_pass_rate"] == 1.0
    assert len(data["points"]) == 1
    point = data["points"][0]
    assert point["submission_count"] == 2
    assert point["average_score"] == 69.0
    assert point["self_test_pass_rate"] == 1.0
    assert point["average_dimensions"]["correctness_risk"] == 63.0


def test_overview_returns_next_practice_task(client: TestClient) -> None:
    body = register(client, email="tracking-next@example.com")
    token = body["access_token"]
    route, _task = prepare_route(client, token)
    stage = route["stages"][0]
    week = stage["weeks"][0]
    response = client.post(
        "/api/v1/tasks",
        headers=auth_header(token),
        json={
            "route_id": route["id"],
            "stage_id": stage["id"],
            "week_id": week["id"],
            "title": "两数之和练习",
            "task_type": "algorithm",
            "priority": "P1",
            "estimated_minutes": 45,
            "planned_date": "2099-01-03",
            "deliverable": "代码提交",
            "acceptance_criteria": "通过自测并复盘",
            "capability_tags": ["algorithm.array"],
        },
    )
    assert response.status_code == 201, response.text
    task = response.json()

    overview = client.get(
        "/api/v1/practice/overview",
        headers=auth_header(token),
    )
    assert overview.status_code == 200
    next_task = overview.json()["next_task"]
    assert next_task["task_id"] == task["id"]
    assert next_task["title"] == "两数之和练习"


def test_empty_overview_and_trends_do_not_fake_scores(
    client: TestClient,
) -> None:
    body = register(client, email="tracking-empty@example.com")
    token = body["access_token"]
    overview = client.get(
        "/api/v1/practice/overview",
        headers=auth_header(token),
    )
    assert overview.status_code == 200
    stats = overview.json()["stats"]
    assert stats["submission_count"] == 0
    assert stats["average_score"] is None
    assert stats["highest_score"] is None
    assert stats["improvement_completion_rate"] is None

    trends = client.get(
        "/api/v1/dashboard/code-trends?days=30",
        headers=auth_header(token),
    )
    assert trends.status_code == 200
    assert trends.json()["points"] == []
    assert trends.json()["average_score"] is None
    assert trends.json()["highest_score"] is None


def test_not_evaluated_does_not_enter_average(
    client: TestClient,
) -> None:
    body = register(client, email="tracking-not-evaluated@example.com")
    token = body["access_token"]
    _grant_code_consent(client, token)
    created = _submit(client, token)
    assert created["review_status"] == "not_evaluated"

    overview = client.get(
        "/api/v1/practice/overview",
        headers=auth_header(token),
    )
    stats = overview.json()["stats"]
    assert stats["submission_count"] == 1
    assert stats["scored_submission_count"] == 0
    assert stats["average_score"] is None
    assert stats["highest_score"] is None

    trends = client.get(
        "/api/v1/dashboard/code-trends?days=7",
        headers=auth_header(token),
    )
    point = trends.json()["points"][0]
    assert point["submission_count"] == 1
    assert point["scored_submission_count"] == 0
    assert point["average_score"] is None
    assert point["highest_score"] is None


def test_history_status_filters_and_user_isolation(
    client: TestClient, monkeypatch
) -> None:
    _fake_provider(monkeypatch, _review_payload())
    body = register(client, email="tracking-history@example.com")
    token = body["access_token"]
    _grant_code_consent(client, token)
    reviewed = _submit(client, token)

    monkeypatch.setattr(
        code_review_service,
        "get_code_review_provider",
        lambda: _FailingProvider(),
    )
    failed = _submit(client, token)
    assert failed["review_status"] == "failed"

    reviewed_filter = client.get(
        "/api/v1/practice/submissions?review_status=reviewed",
        headers=auth_header(token),
    )
    assert reviewed_filter.status_code == 200
    assert [item["id"] for item in reviewed_filter.json()["items"]] == [
        reviewed["id"]
    ]

    failed_filter = client.get(
        "/api/v1/practice/submissions?review_status=failed",
        headers=auth_header(token),
    )
    assert [item["id"] for item in failed_filter.json()["items"]] == [
        failed["id"]
    ]

    excluded = client.get(
        f"/api/v1/practice/submissions?exclude_id={reviewed['id']}",
        headers=auth_header(token),
    )
    assert all(item["id"] != reviewed["id"] for item in excluded.json()["items"])

    alice_improvements = client.get(
        "/api/v1/practice/improvements?status=all",
        headers=auth_header(token),
    ).json()["items"]
    assert alice_improvements

    bob = register(client, email="tracking-bob@example.com")
    other = client.get(
        "/api/v1/practice/improvements?status=all",
        headers=auth_header(bob["access_token"]),
    )
    assert other.json()["total"] == 0

    forbidden_improvement = client.patch(
        f"/api/v1/practice/improvements/{alice_improvements[0]['id']}",
        headers=auth_header(bob["access_token"]),
        json={"version": 1, "status": "completed"},
    )
    assert forbidden_improvement.status_code == 404

    forbidden_followups = client.get(
        f"/api/v1/practice/evaluations/{reviewed['latest_evaluation_id']}/followups",
        headers=auth_header(bob["access_token"]),
    )
    assert forbidden_followups.status_code == 404
