# -*- coding: utf-8 -*-
"""半截证归空。

half_inf_torn 灌进去时半截证位亮；把证卡归空（抽除）后，
鼓上令却仍标「成」——证空却令仍成，整笔错：
五处对拍必须翻出 半胀-E003（前缀「半胀」），眉徽禁亮、钉板不涂，
回写闸门红。错码簿里「半胀-E001 半截胀未回滚」在册。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db import connect, rows
from app.modules.胀令半截回滚 import (
    备景,
    归空半截证,
    五处对拍,
    导出半截证,
    错码簿,
    半胀错,
    守卫可回写,
    码_证空令成,
    码_半截未回滚,
    景_TORN,
)
from app.modules.胀令半截回滚._ledger import 确保半胀表


def test_错码在册且前缀半胀(半胀环境):
    簿 = {x["码"]: x["名"] for x in 错码簿()}
    assert 码_半截未回滚 in 簿
    assert 簿[码_半截未回滚] == "半截胀未回滚"
    assert all(code.startswith("半胀") for code in 簿)


def test_证归空却令仍成整笔错(半胀环境):
    m = 备景(景_TORN)
    证号 = m["证号"]

    # 归空前：证位亮，导出有四列
    五0 = 五处对拍("签001")
    assert 五0["半截证位亮"] is True
    assert len(导出半截证("签001")) == 1

    # 证归空
    r = 归空半截证(证号)
    assert r["ok"] is True and r["归空张数"] == 1
    assert 导出半截证("签001") == []  # 核上证栏空了

    # 鼓上令仍是「成」→ 整笔错
    五 = 五处对拍("签001")
    assert 五["半截证位亮"] is False
    assert 五["鼓态"] == "成"
    码集 = {t["码"] for t in 五["拧花"]}
    assert 码_证空令成 in 码集
    assert 码_证空令成 in 五["错码"]
    assert any("证空却令仍成" in t["消息"] for t in 五["拧花"])

    # fail-closed：眉徽禁、钉板不涂
    assert 五["眉徽可回写"] is False
    assert 五["眉上可回写徽"] == "禁"
    assert 五["钉板还涂可回写"] is False
    assert 五["可回写真源"] is False

    # 闸门按账上令号直打 → 红，错码 E003
    con = connect()
    确保半胀表(con)
    try:
        with pytest.raises(半胀错) as ei:
            守卫可回写(con, 签号="签001", 账号="账001")
        assert ei.value.code == 码_证空令成
        assert ei.value.code.startswith("半胀")
    finally:
        con.close()

    # 错码计数被记上
    簿 = {x["码"]: x for x in 错码簿()}
    assert 簿[码_证空令成]["计数"] >= 1
    assert 簿[码_证空令成]["最近令号"] == "令001"


def test_证归空后HTTP五处与强写皆红(半胀环境):
    m = 备景(景_TORN)
    归空半截证(m["证号"])
    with TestClient(app) as c:
        v = c.get("/api/半胀/五处", params={"签号": "签001"}).json()
        assert v["眉徽可回写"] is False
        assert any(t["码"] == 码_证空令成 for t in v["拧花"])

        r = c.post("/api/半胀/强回写", json={"签号": "签001"})
        b = r.json()
        assert b["ok"] is False and b["红"] is True
        assert b["code"].startswith("半胀")

        # 老回写入口（宿侧可分回写）同样被闸住
        r2 = c.post("/api/宿侧可分回写", json={"签号": "签001"})
        b2 = r2.json()
        assert b2["ok"] is False
        assert b2.get("红") is True
        assert b2["code"].startswith("半胀")

    # 页池与账都没被强写改动
    con = connect()
    try:
        仓 = rows(con, "SELECT 空闲页 FROM 宿页仓 WHERE 仓号='仓甲'")[0]
        账 = rows(con, "SELECT 态,已回写 FROM 可分账 WHERE 账号='账001'")[0]
        assert 仓["空闲页"] == 4096
        assert 账["态"] == "待" and 账["已回写"] == 0
    finally:
        con.close()
