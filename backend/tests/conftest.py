# -*- coding: utf-8 -*-
"""半胀袋测试共享夹具：每个用例一个独立临时数据目录。"""
from __future__ import annotations

from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
WORKSPACE = BACKEND.parent
FIXTURES = WORKSPACE / "fixtures"


@pytest.fixture
def 半胀环境(tmp_path, monkeypatch):
    数据目录 = tmp_path / "data"
    monkeypatch.setenv("数据目录", str(数据目录))
    monkeypatch.setenv("预置目录", str(FIXTURES))

    from app.seed import 初始化库
    初始化库()

    from app import service

    class 环境:
        @staticmethod
        def 挂签钉水(目标页: int = 512, 签号: str | None = None) -> tuple[str, dict]:
            """联调起点：挂宿页仓 → 挂客机囊签（预置两签）→ 钉目标水位。"""
            a = service.灌入宿页()
            assert a.get("ok"), a
            b = service.挂客机囊签()
            assert b.get("ok"), b
            c = service.钉目标水位(签号=签号, 目标页=目标页)
            assert c.get("ok"), c
            return c["签号"], c

        @staticmethod
        def 空闲页() -> int:
            from app.db import connect, rows
            con = connect()
            try:
                r = rows(con, "SELECT 空闲页 FROM 宿页仓 WHERE 仓号='仓甲'")
                return int(r[0]["空闲页"]) if r else -1
            finally:
                con.close()

    return 环境()
