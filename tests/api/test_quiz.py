from __future__ import annotations

from typing import Any

from app.core.errors import AppError
from app.services import quiz_service
from fastapi.testclient import TestClient

from tests.api.test_auth import auth_header, register


def _grant_quiz_consent(client: TestClient, token: str) -> None:
    response = client.put(
        "/api/v1/consents",
        headers=auth_header(token),
        json={"scope": "ai_quiz_feedback", "version": "v1", "granted": True},
    )
    assert response.status_code == 200, response.text


def _create_target(client: TestClient, token: str) -> dict:
    response = client.post(
        "/api/v1/job-targets",
        headers=auth_header(token),
        json={"title": "后端工程师", "is_primary": True},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _questions(target_id: str) -> dict:
    types = ["basic", "principle", "project", "scenario"]
    return {
        "questions": [
            {
                "question_type": types[index - 1],
                "text": f"第 {index} 题：请说明后端系统设计中的一个关键取舍。",
                "hint": "结合你做过的项目",
                "source_type": "job_target",
                "source_id": target_id,
                "capability_code": "system_design",
                "knowledge_point": "系统设计",
            }
            for index in range(1, 5)
        ]
    }


def _feedback(score: int = 80, followups: list[str] | None = None) -> dict:
    dimension = {
        "score": score,
        "reason": "回答覆盖主要概念",
        "gaps": [] if score >= 60 else ["缺少关键边界"],
    }
    return {
        "summary": "回答基本准确，但需要补充取舍和边界。",
        "dimensions": {
            "accuracy": dimension,
            "completeness": dimension,
            "depth": dimension,
            "structure": dimension,
        },
        "strengths": ["能说明主要流程"],
        "gaps": [] if score >= 60 else ["缺少边界"],
        "reference_points": ["请求链路", "失败处理", "容量取舍"],
        "followups": followups
        if followups is not None
        else ["如果流量翻倍，瓶颈在哪里？"],
    }


class _FakeProvider:
    name = "fake"
    model = "fake-quiz-v1"

    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        return self.payload


class _FailingProvider:
    name = "fake"
    model = "fake-quiz-v1"

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        raise AppError(
            "AI_PROVIDER_ERROR",
            "模拟反馈失败",
            status_code=502,
            retryable=True,
        )


def _fake_quiz(monkeypatch, payload: dict[str, Any]) -> _FakeProvider:
    provider = _FakeProvider(payload)
    monkeypatch.setattr(
        quiz_service,
        "get_quiz_provider",
        lambda: provider,
    )
    return provider


def _open_session(
    client: TestClient,
    token: str,
    target_id: str,
    monkeypatch,
    on_date: str = "2099-02-01",
) -> dict:
    _fake_quiz(monkeypatch, _questions(target_id))
    response = client.post(
        f"/api/v1/quizzes/today?date={on_date}",
        headers=auth_header(token),
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_daily_quiz_session_draft_submit_feedback_and_restore(
    client: TestClient, monkeypatch
) -> None:
    body = register(client, email="quiz-flow@example.com")
    token = body["access_token"]
    _grant_quiz_consent(client, token)
    target = _create_target(client, token)
    session = _open_session(client, token, target["id"], monkeypatch)
    assert session["status"] == "ready"
    assert session["question_count"] == 4
    assert len(session["questions"]) == 4

    restored = client.get(
        "/api/v1/quizzes/today?date=2099-02-01",
        headers=auth_header(token),
    )
    assert restored.json()["id"] == session["id"]

    question = session["questions"][0]
    draft = client.put(
        f"/api/v1/quizzes/sessions/{session['id']}/questions/{question['id']}/draft",
        headers=auth_header(token),
        json={"answer_text": "先说明请求链路。"},
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["status"] == "draft"
    assert draft.json()["version"] == 1

    draft2 = client.put(
        f"/api/v1/quizzes/sessions/{session['id']}/questions/{question['id']}/draft",
        headers=auth_header(token),
        json={"answer_text": "先说明请求链路和失败处理。", "version": 1},
    )
    assert draft2.status_code == 200
    assert draft2.json()["version"] == 2

    _fake_quiz(monkeypatch, _feedback(score=80, followups=["追问一", "追问二"]))
    submitted = client.post(
        f"/api/v1/quizzes/sessions/{session['id']}/questions/{question['id']}/submit",
        headers=auth_header(token),
        json={
            "answer_text": "先说明请求链路和失败处理，再说明容量取舍。",
            "elapsed_seconds": 90,
            "version": 2,
        },
    )
    assert submitted.status_code == 200, submitted.text
    answer = submitted.json()
    assert answer["status"] == "submitted"
    assert answer["feedback_status"] == "succeeded"
    assert answer["score"] == 80
    assert answer["feedback"]["reference_points"]
    assert len(answer["followups"]) == 2

    session_detail = client.get(
        f"/api/v1/quizzes/sessions/{session['id']}",
        headers=auth_header(token),
    )
    assert session_detail.status_code == 200
    assert session_detail.json()["progress"]["answered"] == 1
    assert session_detail.json()["progress"]["completed"] is False


def test_followup_answer_and_timer(client: TestClient, monkeypatch) -> None:
    body = register(client, email="quiz-followup@example.com")
    token = body["access_token"]
    _grant_quiz_consent(client, token)
    target = _create_target(client, token)
    session = _open_session(client, token, target["id"], monkeypatch)
    question = session["questions"][0]

    _fake_quiz(monkeypatch, _feedback(score=80, followups=["追问：瓶颈在哪里？"]))
    answer = client.post(
        f"/api/v1/quizzes/sessions/{session['id']}/questions/{question['id']}/submit",
        headers=auth_header(token),
        json={"answer_text": "请求链路和容量。"},
    ).json()
    followup = answer["followups"][0]

    paused = client.post(
        f"/api/v1/quizzes/sessions/{session['id']}/timer",
        headers=auth_header(token),
        json={"action": "pause"},
    )
    assert paused.status_code == 200
    assert paused.json()["is_paused"] is True
    resumed = client.post(
        f"/api/v1/quizzes/sessions/{session['id']}/timer",
        headers=auth_header(token),
        json={"action": "resume"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["is_paused"] is False

    _fake_quiz(monkeypatch, _feedback(score=70, followups=[]))
    answered = client.post(
        f"/api/v1/quizzes/followups/{followup['id']}/answer",
        headers=auth_header(token),
        json={"answer_text": "瓶颈首先在数据库连接池。"},
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["status"] == "answered"
    assert answered.json()["feedback_status"] == "succeeded"
    assert answered.json()["score"] == 70


def test_low_score_creates_one_mistake_and_feedback_retry(
    client: TestClient, monkeypatch
) -> None:
    body = register(client, email="quiz-mistake@example.com")
    token = body["access_token"]
    _grant_quiz_consent(client, token)
    target = _create_target(client, token)
    session = _open_session(client, token, target["id"], monkeypatch)
    question = session["questions"][0]

    _fake_quiz(monkeypatch, _feedback(score=30))
    answer = client.post(
        f"/api/v1/quizzes/sessions/{session['id']}/questions/{question['id']}/submit",
        headers=auth_header(token),
        json={"answer_text": "不知道。"},
    ).json()
    assert answer["score"] == 30
    assert answer["mistake_id"]

    # Submit another question with a failing provider, then retry feedback.
    question2 = session["questions"][1]
    monkeypatch.setattr(
        quiz_service,
        "get_quiz_provider",
        lambda: _FailingProvider(),
    )
    failed = client.post(
        f"/api/v1/quizzes/sessions/{session['id']}/questions/{question2['id']}/submit",
        headers=auth_header(token),
        json={"answer_text": "暂时不会。"},
    )
    assert failed.status_code == 200, failed.text
    failed_answer = failed.json()
    assert failed_answer["feedback_status"] == "failed"

    _fake_quiz(monkeypatch, _feedback(score=75))
    retried = client.post(
        f"/api/v1/quizzes/answers/{failed_answer['id']}/feedback/retry",
        headers=auth_header(token),
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["feedback_status"] == "succeeded"
    assert retried.json()["score"] == 75


def test_quiz_completes_after_all_answers_and_can_restart(
    client: TestClient, monkeypatch
) -> None:
    body = register(client, email="quiz-complete@example.com")
    token = body["access_token"]
    _grant_quiz_consent(client, token)
    target = _create_target(client, token)
    session = _open_session(client, token, target["id"], monkeypatch)

    _fake_quiz(monkeypatch, _feedback(score=75))
    for question in session["questions"]:
        response = client.post(
            f"/api/v1/quizzes/sessions/{session['id']}/questions/{question['id']}/submit",
            headers=auth_header(token),
            json={"answer_text": "回答覆盖主要取舍。"},
        )
        assert response.status_code == 200, response.text

    completed = client.get(
        f"/api/v1/quizzes/sessions/{session['id']}",
        headers=auth_header(token),
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["progress"]["completed"] is True
    assert completed.json()["progress"]["answered"] == 4

    _fake_quiz(monkeypatch, _questions(target["id"]))
    restarted = client.post(
        "/api/v1/quizzes/today?date=2099-02-01&restart=true",
        headers=auth_header(token),
    )
    assert restarted.status_code == 200, restarted.text
    assert restarted.json()["id"] != session["id"]
    assert restarted.json()["sequence_no"] == 2


def test_quiz_generation_can_retry_after_ai_failure(
    client: TestClient, monkeypatch
) -> None:
    body = register(client, email="quiz-retry@example.com")
    token = body["access_token"]
    _grant_quiz_consent(client, token)
    target = _create_target(client, token)
    monkeypatch.setattr(
        quiz_service,
        "get_quiz_provider",
        lambda: _FailingProvider(),
    )
    failed = client.post(
        "/api/v1/quizzes/today?date=2099-02-02",
        headers=auth_header(token),
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"

    _fake_quiz(monkeypatch, _questions(target["id"]))
    retried = client.post(
        f"/api/v1/quizzes/sessions/{failed.json()['id']}/retry-generation",
        headers=auth_header(token),
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "ready"
    assert len(retried.json()["questions"]) == 4


def test_quiz_is_user_isolated(client: TestClient, monkeypatch) -> None:
    alice = register(client, email="quiz-alice@example.com")
    bob = register(client, email="quiz-bob@example.com")
    _grant_quiz_consent(client, alice["access_token"])
    target = _create_target(client, alice["access_token"])
    session = _open_session(client, alice["access_token"], target["id"], monkeypatch)

    other_session = client.get(
        f"/api/v1/quizzes/sessions/{session['id']}",
        headers=auth_header(bob["access_token"]),
    )
    assert other_session.status_code == 404
    other_today = client.get(
        "/api/v1/quizzes/today?date=2099-02-01",
        headers=auth_header(bob["access_token"]),
    )
    assert other_today.status_code == 403
    assert other_today.json()["error"]["code"] == "AI_CONSENT_REQUIRED"
