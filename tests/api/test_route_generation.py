from __future__ import annotations

from typing import Any

from app.core.errors import AppError
from app.services import route_generation_service
from fastapi.testclient import TestClient

from tests.api.test_auth import auth_header, register


def _grant_route_consent(client: TestClient, token: str) -> None:
    response = client.put(
        "/api/v1/consents",
        headers=auth_header(token),
        json={"scope": "ai_route_generation", "version": "v1", "granted": True},
    )
    assert response.status_code == 200, response.text


def _input(**overrides: object) -> dict:
    data = {
        "target_role": "后端开发工程师",
        "weeks": 2,
        "daily_minutes": 120,
        "resume_summary": "有 3 年后端经验，熟悉 Python 和 MySQL。",
        "project_summary": "做过订单系统和库存服务。",
        "dilemma": "项目表达不够系统。",
        "focus_areas": ["系统设计", "项目表达"],
    }
    data.update(overrides)
    return data


def _task(title: str, minutes: int = 60, day: int = 1) -> dict:
    return {
        "title": title,
        "task_type": "engineering",
        "priority": "P1",
        "estimated_minutes": minutes,
        "day_index": day,
        "deliverable": f"{title}产出",
        "acceptance_criteria": f"完成{title}并记录",
        "capability_tags": ["backend"],
        "resources": [],
    }


def _generation_data(**overrides: Any) -> dict:
    data = {
        "diagnosis": {
            "summary": "有一定后端基础，需要补系统设计和项目表达。",
            "existing_strengths": ["Python 后端经验"],
            "priority_gaps": ["系统设计表达"],
            "resume_issues": ["项目描述缺少量化结果"],
            "project_issues": ["订单系统未说明取舍"],
            "risks": ["目标周期较短"],
            "recommendations": ["先补系统设计，再做项目复盘"],
            "basis": [
                {"source": "resume", "quote": "3 年后端经验"},
                {"source": "project", "quote": "订单系统"},
            ],
            "needs_more_info": [],
        },
        "draft": {
            "title": "后端系统设计冲刺",
            "summary": "两周边补系统设计边整理项目表达。",
            "stages": [
                {
                    "name": "系统设计基础",
                    "objective": "掌握容量、缓存和一致性基础",
                    "weight": 1,
                    "start_week": 1,
                    "end_week": 2,
                    "weeks": [
                        {
                            "week_no": 1,
                            "focus": "容量与缓存",
                            "milestone": "完成一个缓存方案评审",
                            "tasks": [_task("缓存方案设计")],
                        },
                        {
                            "week_no": 2,
                            "focus": "一致性与项目表达",
                            "milestone": "完成项目复盘稿",
                            "tasks": [_task("订单系统复盘", day=2)],
                        },
                    ],
                }
            ],
        },
        "assumptions": ["每周可投入 2 天"],
        "warnings": [],
    }
    data.update(overrides)
    return data


class _FakeProvider:
    name = "fake"
    model = "fake-route-v1"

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
    model = "fake-route-v1"

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        raise AppError(
            "AI_PROVIDER_ERROR",
            "模拟路线生成失败",
            status_code=502,
            retryable=True,
        )


def _fake_route(monkeypatch, payload: dict[str, Any]) -> _FakeProvider:
    provider = _FakeProvider(payload)
    monkeypatch.setattr(
        route_generation_service,
        "get_route_generation_provider",
        lambda: provider,
    )
    return provider


def _generate(client: TestClient, token: str, **overrides: object) -> dict:
    response = client.post(
        "/api/v1/routes/generate",
        headers=auth_header(token),
        json=_input(**overrides),
    )
    assert response.status_code == 202, response.text
    return response.json()


def test_generate_preview_confirm_creates_draft_route(
    client: TestClient, monkeypatch
) -> None:
    _fake_route(monkeypatch, _generation_data())
    body = register(client, email="route-gen@example.com")
    token = body["access_token"]
    _grant_route_consent(client, token)
    created = _generate(client, token)
    assert created["status"] == "succeeded"

    generation = client.get(
        f"/api/v1/routes/generations/{created['request_id']}",
        headers=auth_header(token),
    )
    assert generation.status_code == 200, generation.text
    data = generation.json()
    assert data["diagnosis"]["priority_gaps"] == ["系统设计表达"]
    assert data["draft_id"]
    draft_id = data["draft_id"]

    draft = client.get(
        f"/api/v1/routes/drafts/{draft_id}",
        headers=auth_header(token),
    )
    assert draft.status_code == 200, draft.text
    draft_data = draft.json()
    assert draft_data["confirmable"] is True
    assert draft_data["version"] == 1
    assert draft_data["capacity"]["total_planned_minutes"] == 120
    assert draft_data["capacity"]["total_capacity_minutes"] == 1344
    assert draft_data["stage_count"] == 1

    preview = client.post(
        f"/api/v1/routes/drafts/{draft_id}/preview",
        headers=auth_header(token),
        json={"version": 1, "daily_minutes": 180},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["version"] == 2
    assert preview.json()["capacity"]["total_capacity_minutes"] == 2016

    validation = client.get(
        f"/api/v1/routes/drafts/{draft_id}/validate?version=2",
        headers=auth_header(token),
    )
    assert validation.status_code == 200, validation.text
    assert validation.json()["confirmable"] is True

    versions = client.get(
        f"/api/v1/routes/drafts/{draft_id}/versions",
        headers=auth_header(token),
    )
    assert [item["version"] for item in versions.json()] == [2, 1]

    stale = client.post(
        f"/api/v1/routes/drafts/{draft_id}/preview",
        headers=auth_header(token),
        json={"version": 1, "daily_minutes": 200},
    )
    assert stale.status_code == 409

    confirmed = client.post(
        f"/api/v1/routes/drafts/{draft_id}/confirm",
        headers=auth_header(token),
        json={"version": 2},
    )
    assert confirmed.status_code == 201, confirmed.text
    route_id = confirmed.json()["route_id"]
    route = client.get(
        f"/api/v1/routes/{route_id}",
        headers=auth_header(token),
    )
    assert route.status_code == 200
    route_data = route.json()
    assert route_data["status"] == "draft"
    assert route_data["source_type"] == "ai_generated"
    assert len(route_data["stages"]) == 1
    assert route_data["stages"][0]["weeks"][0]["tasks"][0]["title"] == "缓存方案设计"


def test_capacity_blocks_confirm_and_stage_lock_adjustment(
    client: TestClient, monkeypatch
) -> None:
    _fake_route(monkeypatch, _generation_data())
    body = register(client, email="route-capacity@example.com")
    token = body["access_token"]
    _grant_route_consent(client, token)
    created = _generate(client, token, daily_minutes=30)
    generation = client.get(
        f"/api/v1/routes/generations/{created['request_id']}",
        headers=auth_header(token),
    ).json()
    draft_id = generation["draft_id"]
    draft = client.get(
        f"/api/v1/routes/drafts/{draft_id}",
        headers=auth_header(token),
    ).json()
    assert draft["confirmable"] is False
    assert any(
        issue["code"] in {"CAPACITY_EXCEEDED", "DAILY_CAPACITY_EXCEEDED"}
        for issue in draft["issues"]
    )
    blocked = client.post(
        f"/api/v1/routes/drafts/{draft_id}/confirm",
        headers=auth_header(token),
        json={"version": 1},
    )
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "ROUTE_DRAFT_NOT_CONFIRMABLE"

    # Restore a valid draft via normal generation for lock/adjustment.
    _fake_route(monkeypatch, _generation_data())
    created2 = _generate(client, token)
    data2 = client.get(
        f"/api/v1/routes/generations/{created2['request_id']}",
        headers=auth_header(token),
    ).json()
    draft2_id = data2["draft_id"]
    draft2 = client.get(
        f"/api/v1/routes/drafts/{draft2_id}",
        headers=auth_header(token),
    ).json()
    stage_id = draft2["structure"]["stages"][0]["id"]

    locked = client.patch(
        f"/api/v1/routes/drafts/{draft2_id}/stages/{stage_id}/lock",
        headers=auth_header(token),
        json={"version": 1, "locked": True},
    )
    assert locked.status_code == 200, locked.text
    assert locked.json()["version"] == 2
    assert locked.json()["structure"]["stages"][0]["locked"] is True

    adjustment_blocked = client.post(
        f"/api/v1/routes/drafts/{draft2_id}/stages/{stage_id}/adjust",
        headers=auth_header(token),
        json={"version": 2, "instruction": "压缩到一周"},
    )
    assert adjustment_blocked.status_code == 409
    assert adjustment_blocked.json()["error"]["code"] == "STAGE_LOCKED"


def test_ungrounded_diagnosis_is_not_written_as_draft(
    client: TestClient, monkeypatch
) -> None:
    data = _generation_data()
    data["diagnosis"]["basis"][0]["quote"] = "用户没有说过的经历"
    _fake_route(monkeypatch, data)
    body = register(client, email="route-grounding@example.com")
    token = body["access_token"]
    _grant_route_consent(client, token)
    created = _generate(client, token)
    assert created["status"] in {"failed", "needs_review"}
    generation = client.get(
        f"/api/v1/routes/generations/{created['request_id']}",
        headers=auth_header(token),
    )
    assert generation.status_code == 200
    assert generation.json()["draft_id"] is None


def test_stage_adjustment_preserves_other_stages(
    client: TestClient, monkeypatch
) -> None:
    data = _generation_data()
    data["draft"]["stages"].append(
        {
            "name": "项目表达",
            "objective": "整理项目复盘",
            "weight": 1,
            "start_week": 2,
            "end_week": 2,
            "weeks": [
                {
                    "week_no": 2,
                    "focus": "项目表达",
                    "milestone": "复盘稿完成",
                    "tasks": [_task("项目复盘", day=3)],
                }
            ],
        }
    )
    # Keep weeks continuous: first stage must end at week 1.
    data["draft"]["stages"][0]["end_week"] = 1
    data["draft"]["stages"][0]["weeks"] = data["draft"]["stages"][0]["weeks"][:1]
    _fake_route(monkeypatch, data)
    body = register(client, email="route-adjust@example.com")
    token = body["access_token"]
    _grant_route_consent(client, token)
    created = _generate(client, token)
    generation = client.get(
        f"/api/v1/routes/generations/{created['request_id']}",
        headers=auth_header(token),
    ).json()
    draft_id = generation["draft_id"]
    draft = client.get(
        f"/api/v1/routes/drafts/{draft_id}",
        headers=auth_header(token),
    ).json()
    target = draft["structure"]["stages"][0]
    stage_id = target["id"]
    before_second = draft["structure"]["stages"][1]

    adjusted_stage = {
        "stage": {
            "name": target["name"],
            "objective": target["objective"],
            "weight": target["weight"],
            "start_week": 1,
            "end_week": 1,
            "weeks": [
                {
                    "week_no": 1,
                    "focus": "压缩后的基础",
                    "milestone": "完成压缩方案",
                    "tasks": [_task("压缩方案", minutes=45)],
                }
            ],
        },
        "summary": "压缩第一周任务",
        "warnings": [],
    }
    _fake_route(monkeypatch, adjusted_stage)
    adjusted = client.post(
        f"/api/v1/routes/drafts/{draft_id}/stages/{stage_id}/adjust",
        headers=auth_header(token),
        json={"version": 1, "instruction": "压缩第一周"},
    )
    assert adjusted.status_code == 200, adjusted.text
    result = adjusted.json()["draft"]
    assert result["version"] == 2
    assert result["structure"]["stages"][0]["weeks"][0]["tasks"][0]["title"] == "压缩方案"
    assert result["structure"]["stages"][1] == before_second


def test_generation_requires_consent_and_retries(
    client: TestClient, monkeypatch
) -> None:
    body = register(client, email="route-retry@example.com")
    token = body["access_token"]
    no_consent = client.post(
        "/api/v1/routes/generate",
        headers=auth_header(token),
        json=_input(),
    )
    assert no_consent.status_code == 403
    assert no_consent.json()["error"]["code"] == "AI_CONSENT_REQUIRED"

    _grant_route_consent(client, token)
    monkeypatch.setattr(
        route_generation_service,
        "get_route_generation_provider",
        lambda: _FailingProvider(),
    )
    failed = _generate(client, token)
    assert failed["status"] == "failed"
    generation = client.get(
        f"/api/v1/routes/generations/{failed['request_id']}",
        headers=auth_header(token),
    ).json()
    assert generation["status"] == "failed"

    _fake_route(monkeypatch, _generation_data())
    retried = client.post(
        f"/api/v1/routes/generations/{failed['request_id']}/retry",
        headers=auth_header(token),
    )
    assert retried.status_code == 202, retried.text
    assert retried.json()["status"] == "succeeded"

    bob = register(client, email="route-bob@example.com")
    other = client.get(
        f"/api/v1/routes/generations/{failed['request_id']}",
        headers=auth_header(bob["access_token"]),
    )
    assert other.status_code == 404
