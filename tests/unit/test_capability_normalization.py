from __future__ import annotations

from app.services.capability_service import normalize_capability_code


def test_normalize_capability_code_accepts_code_name_and_whitespace(db) -> None:
    assert normalize_capability_code(db, "system_design") == "system_design"
    assert normalize_capability_code(db, "系统设计") == "system_design"
    assert normalize_capability_code(db, " 数据库 ") == "databases"
    assert normalize_capability_code(db, "SYSTEM-DESIGN") == "system_design"


def test_normalize_capability_code_rejects_unknown_and_empty(db) -> None:
    assert normalize_capability_code(db, "项目复盘") is None
    assert normalize_capability_code(db, "") is None
    assert normalize_capability_code(db, None) is None
