from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.api.test_auth import auth_header, register
from tests.api.test_quiz import (
    _create_target,
    _fake_quiz,
    _feedback,
    _grant_quiz_consent,
    _questions,
)


def _account(client: TestClient, email: str) -> str:
    body = register(client, email=email)
    return body["access_token"]


def _setup_mistake(
    client: TestClient, token: str, monkeypatch
) -> str:
    _grant_quiz_consent(client, token)
    target = _create_target(client, token)
    _fake_quiz(monkeypatch, _questions(target["id"]))
    session = client.post(
        "/api/v1/quizzes/today?date=2099-02-01",
        headers=auth_header(token),
    ).json()
    _fake_quiz(monkeypatch, _feedback(score=30))
    answer = client.post(
        f"/api/v1/quizzes/sessions/{session['id']}/questions/{session['questions'][0]['id']}/submit",
        headers=auth_header(token),
        json={"answer_text": "不知道。"},
    ).json()
    assert answer["mistake_id"]
    return answer["mistake_id"]


def test_review_settings_default_update_preview_reset(
    client: TestClient,
) -> None:
    token = _account(client, "review-settings@example.com")
    current = client.get(
        "/api/v1/reviews/settings", headers=auth_header(token)
    )
    assert current.status_code == 200, current.text
    settings = current.json()
    assert settings["intervals"] == [2, 3, 7, 14, 28]
    assert settings["daily_limit"] == 10
    assert settings["capacity_percent"] == 35
    assert settings["is_default"] is True

    preview = client.post(
        "/api/v1/reviews/settings/preview",
        headers=auth_header(token),
        json={
            "intervals": [1, 4, 9],
            "daily_limit": 5,
            "capacity_percent": 20,
            "due_priority": "due_first",
            "preview_date": "2099-03-01",
        },
    )
    assert preview.status_code == 200, preview.text
    assert len(preview.json()["timeline"]) == 3

    invalid = client.put(
        "/api/v1/reviews/settings",
        headers=auth_header(token),
        json={
            "intervals": [4, 3],
            "daily_limit": 5,
            "capacity_percent": 20,
            "due_priority": "due_first",
            "version": settings["version"],
        },
    )
    assert invalid.status_code == 422

    updated = client.put(
        "/api/v1/reviews/settings",
        headers=auth_header(token),
        json={
            "intervals": [1, 4, 9],
            "daily_limit": 5,
            "capacity_percent": 20,
            "due_priority": "alternate",
            "version": settings["version"],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == settings["version"] + 1
    assert updated.json()["is_default"] is False

    conflict = client.put(
        "/api/v1/reviews/settings",
        headers=auth_header(token),
        json={
            "intervals": [2, 3],
            "daily_limit": 5,
            "capacity_percent": 20,
            "version": settings["version"],
        },
    )
    assert conflict.status_code == 409

    reset = client.post(
        "/api/v1/reviews/settings/reset",
        headers=auth_header(token),
        json={"version": updated.json()["version"]},
    )
    assert reset.status_code == 200, reset.text
    assert reset.json()["is_default"] is True
    assert reset.json()["intervals"] == [2, 3, 7, 14, 28]


def test_mistake_review_schedule_and_p1_link(
    client: TestClient, monkeypatch
) -> None:
    token = _account(client, "review-flow@example.com")
    mistake_id = _setup_mistake(client, token, monkeypatch)
    due_date = (date.today() + timedelta(days=2)).isoformat()

    overview = client.get(
        f"/api/v1/reviews/overview?date={due_date}",
        headers=auth_header(token),
    )
    assert overview.status_code == 200, overview.text
    assert overview.json()["due_total"] >= 1

    listed = client.get(
        f"/api/v1/mistakes?due=due&date={due_date}",
        headers=auth_header(token),
    )
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1
    assert listed.json()["items"][0]["id"] == mistake_id
    assert listed.json()["items"][0]["knowledge_points"]

    started = client.post(
        f"/api/v1/reviews/sessions?date={due_date}",
        headers=auth_header(token),
        json={},
    )
    assert started.status_code == 200, started.text
    session = started.json()
    assert session["selected_count"] >= 1
    item = next(item for item in session["items"] if item["mistake"]["id"] == mistake_id)
    assert item["can_submit"] is False
    assert item["original_answer"] is None

    draft = client.put(
        f"/api/v1/reviews/sessions/{session['id']}/items/{item['id']}/draft",
        headers=auth_header(token),
        json={"answer_text": "这次我知道链路和边界。"},
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["answer_version"] == 1

    reveal = client.post(
        f"/api/v1/reviews/sessions/{session['id']}/items/{item['id']}/reveal",
        headers=auth_header(token),
    )
    assert reveal.status_code == 200
    assert reveal.json()["can_submit"] is True
    assert reveal.json()["original_answer"]
    assert reveal.json()["reference_points"]

    result = client.post(
        f"/api/v1/reviews/sessions/{session['id']}/items/{item['id']}/result",
        headers=auth_header(token),
        json={
            "result": "wrong",
            "answer_text": "这次我知道链路和边界。",
            "version": 1,
            "elapsed_seconds": 120,
        },
    )
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["attempt"]["old_stage"] == 0
    assert data["attempt"]["new_stage"] == 0
    assert data["attempt"]["new_due_date"] == (
        date.fromisoformat(due_date) + timedelta(days=1)
    ).isoformat()
    assert "次日" in data["attempt"]["scheduled_reason"]

    detail = client.get(
        f"/api/v1/mistakes/{mistake_id}",
        headers=auth_header(token),
    )
    assert detail.status_code == 200
    assert detail.json()["review_count"] == 1
    assert detail.json()["history"][0]["result"] == "wrong"

    today = client.get(
        f"/api/v1/today?date={due_date}",
        headers=auth_header(token),
    )
    assert today.status_code == 200, today.text
    titles = [item["title"] for item in today.json()["items"]]
    assert any("复习：" in title for title in titles)


def test_review_certain_advances_and_unsure_holds(
    client: TestClient, monkeypatch
) -> None:
    token = _account(client, "review-schedule@example.com")
    mistake_id = _setup_mistake(client, token, monkeypatch)
    first_date = date.today() + timedelta(days=2)
    first = client.post(
        f"/api/v1/reviews/sessions?date={first_date.isoformat()}",
        headers=auth_header(token),
        json={},
    ).json()
    first_item = next(
        item for item in first["items"] if item["mistake"]["id"] == mistake_id
    )
    client.post(
        f"/api/v1/reviews/sessions/{first['id']}/items/{first_item['id']}/reveal",
        headers=auth_header(token),
    )
    certain = client.post(
        f"/api/v1/reviews/sessions/{first['id']}/items/{first_item['id']}/result",
        headers=auth_header(token),
        json={
            "result": "certain",
            "answer_text": "这次能讲清楚。",
            "version": 0,
        },
    )
    assert certain.status_code == 200, certain.text
    assert certain.json()["attempt"]["new_stage"] == 1
    assert certain.json()["attempt"]["new_due_date"] == (
        first_date + timedelta(days=2)
    ).isoformat()

    second_date = first_date + timedelta(days=2)
    second = client.post(
        f"/api/v1/reviews/sessions?date={second_date.isoformat()}",
        headers=auth_header(token),
        json={},
    ).json()
    second_item = next(
        item for item in second["items"] if item["mistake"]["id"] == mistake_id
    )
    client.post(
        f"/api/v1/reviews/sessions/{second['id']}/items/{second_item['id']}/reveal",
        headers=auth_header(token),
    )
    unsure = client.post(
        f"/api/v1/reviews/sessions/{second['id']}/items/{second_item['id']}/result",
        headers=auth_header(token),
        json={
            "result": "unsure",
            "answer_text": "大概记得。",
            "version": 0,
        },
    )
    assert unsure.status_code == 200, unsure.text
    assert unsure.json()["attempt"]["old_stage"] == 1
    assert unsure.json()["attempt"]["new_stage"] == 1
    assert unsure.json()["attempt"]["new_due_date"] == (
        second_date + timedelta(days=3)
    ).isoformat()


def test_review_requires_reveal_and_is_user_isolated(
    client: TestClient, monkeypatch
) -> None:
    token = _account(client, "review-isolation@example.com")
    mistake_id = _setup_mistake(client, token, monkeypatch)
    due_date = (date.today() + timedelta(days=2)).isoformat()
    session = client.post(
        f"/api/v1/reviews/sessions?date={due_date}",
        headers=auth_header(token),
        json={},
    ).json()
    item = next(item for item in session["items"] if item["mistake"]["id"] == mistake_id)

    no_reveal = client.post(
        f"/api/v1/reviews/sessions/{session['id']}/items/{item['id']}/result",
        headers=auth_header(token),
        json={"result": "certain", "answer_text": "答案", "version": 1},
    )
    assert no_reveal.status_code == 422
    assert no_reveal.json()["error"]["code"] == "REVIEW_REVEAL_REQUIRED"

    other = _account(client, "review-other@example.com")
    assert (
        client.get(
            f"/api/v1/reviews/sessions/{session['id']}",
            headers=auth_header(other),
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/mistakes/{mistake_id}",
            headers=auth_header(other),
        ).status_code
        == 404
    )
