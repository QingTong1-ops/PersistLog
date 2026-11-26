from __future__ import annotations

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
    return register(client, email=email)["access_token"]


def test_empty_capability_board_is_unassessed(client: TestClient) -> None:
    token = _account(client, "cap-empty@example.com")
    response = client.get(
        "/api/v1/dashboard/capabilities", headers=auth_header(token)
    )
    assert response.status_code == 200, response.text
    board = response.json()
    assert board["readiness"] is None
    assert board["coverage"] == 0
    assert board["assessed_count"] == 0
    assert board["total_count"] == 11
    assert len(board["capabilities"]) == 11
    assert all(item["assessed"] is False for item in board["capabilities"])
    assert all(item["score"] is None for item in board["capabilities"])
    assert board["low_confidence"] is True


def test_self_assessment_becomes_evidence_and_assessment(
    client: TestClient,
) -> None:
    token = _account(client, "cap-self@example.com")
    created = []
    for score in (70, 80, 90):
        response = client.post(
            "/api/v1/capabilities/self-assessments",
            headers=auth_header(token),
            json={
                "capability_code": "system_design",
                "score": score,
                "source_type": "self_assessment",
                "source_note": "做过一个订单系统设计",
            },
        )
        assert response.status_code == 200, response.text
        created.append(response.json())
    assert len({item["id"] for item in created}) == 3
    assert all(item["base_weight"] == 0.3 for item in created)
    assert all(item["decay_factor"] <= 1 for item in created)

    board = client.get(
        "/api/v1/dashboard/capabilities", headers=auth_header(token)
    ).json()
    system_design = next(
        item for item in board["capabilities"] if item["code"] == "system_design"
    )
    assert system_design["assessed"] is True
    assert system_design["score"] is not None
    assert system_design["evidence_count"] == 3
    assert system_design["confidence"] == 0.6
    assert abs(board["readiness"] - system_design["score"]) < 0.1
    assert board["coverage"] > 0
    assert board["low_confidence"] is True

    detail = client.get(
        "/api/v1/capabilities/system_design", headers=auth_header(token)
    )
    assert detail.status_code == 200
    assert detail.json()["assessed"] is True

    evidence = client.get(
        "/api/v1/capabilities/system_design/evidence",
        headers=auth_header(token),
    )
    assert evidence.status_code == 200
    assert evidence.json()["total"] == 3
    first = evidence.json()["items"][0]
    assert first["effective_weight"] > 0
    assert first["source_type"] == "self_assessment"

    source = client.get(
        f"/api/v1/capability-evidence/{first['id']}/source",
        headers=auth_header(token),
    )
    assert source.status_code == 200
    assert source.json()["available"] is True
    assert source.json()["content"]["verified"] is False


def test_quiz_feedback_creates_capability_evidence(
    client: TestClient, monkeypatch
) -> None:
    token = _account(client, "cap-quiz@example.com")
    _grant_quiz_consent(client, token)
    target = _create_target(client, token)
    _fake_quiz(monkeypatch, _questions(target["id"]))
    session = client.post(
        "/api/v1/quizzes/today?date=2099-02-01",
        headers=auth_header(token),
    ).json()
    _fake_quiz(monkeypatch, _feedback(score=82))
    submitted = client.post(
        f"/api/v1/quizzes/sessions/{session['id']}/questions/{session['questions'][0]['id']}/submit",
        headers=auth_header(token),
        json={"answer_text": "回答系统设计取舍。"},
    )
    assert submitted.status_code == 200, submitted.text

    evidence = client.get(
        "/api/v1/capabilities/system_design/evidence",
        headers=auth_header(token),
    )
    assert evidence.status_code == 200
    assert evidence.json()["total"] == 1
    assert evidence.json()["items"][0]["score"] == 82
    assert evidence.json()["items"][0]["source_type"] == "quiz_answer"

    board = client.get(
        "/api/v1/dashboard/capabilities", headers=auth_header(token)
    ).json()
    assert board["all_evidence_count"] >= 1
    system_design = next(
        item for item in board["capabilities"] if item["code"] == "system_design"
    )
    assert system_design["assessed"] is False
    assert system_design["evidence_count"] == 1
    assert "有效证据不足" in system_design["reason"]


def test_capability_recalculate_and_entry_links(client: TestClient) -> None:
    token = _account(client, "cap-recalc@example.com")
    for score in (60, 70, 80):
        client.post(
            "/api/v1/capabilities/self-assessments",
            headers=auth_header(token),
            json={
                "capability_code": "databases",
                "score": score,
                "source_type": "external_assessment",
                "source_note": "外部测评 70 分",
            },
        )
    result = client.post(
        "/api/v1/capabilities/recalculate",
        headers=auth_header(token),
        json={"reason": "手动刷新"},
    )
    assert result.status_code == 200, result.text
    assert result.json()["snapshot_id"]
    assert result.json()["assessed_count"] >= 1
    assert result.json()["readiness"] is not None

    links = client.get(
        "/api/v1/integrations/entry-links", headers=auth_header(token)
    )
    assert links.status_code == 200
    assert links.json()
    assert all("user" not in item["url"] for item in links.json())

    bad = client.post(
        "/api/v1/capabilities/self-assessments",
        headers=auth_header(token),
        json={
            "capability_code": "unknown",
            "score": 80,
            "source_type": "self_assessment",
            "source_note": "x",
        },
    )
    assert bad.status_code == 404
