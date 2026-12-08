# -*- coding: utf-8 -*-
"""无证强回写红。

撕裂景里半截证被抽走（证卡删除、令底标「证失」）后，
对着那张鼓上仍标成、账仍挂待的令强行回写：
必须红在半胀闸前——包入口抛 半胀错、服务/HTTP 入口返回 ok=False
且错码前缀「半胀」；宿页空闲页不增、可分账不齐。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db import connect, rows
from app.modules.胀令半截回滚 import (
    备景,
    抽走半截证,
    五处对拍,
    导出半截证,
    开胀,
    半胀强回写,
    半胀错,
    景_TORN,
    码_证空令成,
)


def test_证被抽走强写期望红(半胀环境):
    m = 备景(景_TORN)
    证号 = m["证号"]
    assert 五处对拍("签001")["半截证位亮"] is True

    # 证被抽走
    pulled = 抽走半截证(证号)
    assert pulled["ok"] is True
    assert pulled["抽走张数"] == 1
    assert pulled["令底态"] == "证失"

    # 五处立刻翻出矛盾，徽与钉板全闭
    五 = 五处对拍("签001")
    assert 五["眉徽可回写"] is False
    assert 五["钉板还涂可回写"] is False
    assert 五["可回写真源"] is False
    assert any(t["码"] in ("半胀-E001", 码_证空令成) for t in 五["拧花"])

    # 包入口强写 → 抛错，前缀半胀
    with pytest.raises(半胀错) as ei:
        半胀强回写("签001")
    assert ei.value.code.startswith("半胀")
    assert "未回滚" in ei.value.msg or "证空" in ei.value.msg

    # 服务入口（/api/宿侧可分回写 的底层）→ 红字典
    from app import service
    resp = service.宿侧可分回写("签001")
    assert resp["ok"] is False
    assert resp["红"] is True
    assert resp["code"].startswith("半胀")

    # HTTP 两个入口都红
    with TestClient(app) as c:
        r1 = c.post("/api/半胀/强回写", json={"签号": "签001"})
        b1 = r1.json()
        assert b1["ok"] is False and b1["红"] is True
        assert b1["code"].startswith("半胀")

        r2 = c.post("/api/宿侧可分回写", json={"签号": "签001"})
        b2 = r2.json()
        assert b2["ok"] is False and b2.get("红") is True
        assert b2["code"].startswith("半胀")

    # 红了就不许有任何回写副作用
    con = connect()
    try:
        仓 = rows(con, "SELECT 空闲页 FROM 宿页仓 WHERE 仓号='仓甲'")[0]
        assert int(仓["空闲页"]) == 4096  # 撕裂 seed 初始空闲

        账 = rows(con, "SELECT 态,已回写 FROM 可分账 WHERE 账号='账001'")[0]
        assert 账["态"] == "待"
        assert int(账["已回写"]) == 0

        签 = rows(con, "SELECT 态 FROM 客机囊签 WHERE 签号='签001'")[0]
        assert 签["态"] == "胀中"  # 没被回写推进到稳
    finally:
        con.close()


def test_无签号强写也不跨签误放(半胀环境):
    """邻签另开自己的胀令时，本签证被抽走不会波及其它签的真源判断。"""
    备景(景_TORN)
    抽走半截证("半证-TORN-G1")

    # 另挂邻签 签002 并钉水、走一条完整绿链（直接用底层 service 造）
    from app import service
    service.灌入宿页()  # 仓已在（备景已灌仓，幂等返回）
    # 备景只插了签001；手工加邻签与钉
    con = connect()
    con.execute(
        "INSERT INTO 客机囊签(签号,机号,名文,现囊页,态) VALUES (?,?,?,?,?)",
        ("签002", "机乙", "网关客机·邻签", 0, "闲"),
    )
    con.execute(
        "INSERT INTO 水位钉板(钉号,签号,目标页,态) VALUES (?,?,?,?)",
        ("钉002", "签002", 256, "钉"),
    )
    con.commit()
    con.close()

    # 邻签自己开胀（满笔绿）
    r = 开胀("签002")
    assert r["ok"] and r["断写"] is False
    assert r["签号"] == "签002"
    assert r["证号"].startswith("半证-")
    # 邻签视图是绿的，且其导出只含自己的世代
    五邻 = 五处对拍("签002")
    assert 五邻["眉徽可回写"] is True
    导出邻 = 导出半截证("签002")
    assert all(x["签号"] == "签002" for x in 导出邻)
    assert all(x["证号"] != "半证-TORN-G1" for x in 导出邻)
    # 本签仍是红
    五本 = 五处对拍("签001")
    assert 五本["眉徽可回写"] is False
