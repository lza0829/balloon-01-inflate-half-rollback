# -*- coding: utf-8 -*-
"""断写禁回写。

联调第一截：挂签、钉水位 → 胀令写到中腰（第 4/8 笔）断写 →
半截证翻得出来（栏内只有 签号/令号/半截世代/证号）→
五处同看：证亮、鼓半写、眉徽禁、钉板不涂 →
任何回写入口都红（错码前缀「半胀」，主码 半胀-E001 半截胀未回滚）→
同票事务撤令后鼓态退回待写，半截世代仍带得出去。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.胀令半截回滚 import (
    半胀错,
    半胀强回写,
    导出半截证,
    五处对拍,
    开胀,
    同票撤令,
    令腰笔序,
    总笔数,
    码_半截未回滚,
)
from app.modules.胀令半截回滚._ledger import 守卫可回写
from app.db import connect


def test_断写后该令不得当可回写真源(半胀环境):
    签号, 钉 = 半胀环境.挂签钉水(目标页=512)
    assert 钉["目标页"] == 512

    # 墨水停在令腰：第 4 笔（共 8 笔）
    r = 开胀(签号, 断笔=令腰笔序)
    assert r["ok"] is True
    assert r["断写"] is True
    assert r["杀点笔序"] == 4 == 令腰笔序
    assert r["停笔"] == 4 and r["总笔数"] == 总笔数 == 8
    assert r["令号"] == "令001"
    assert r["半写页"] == 256  # 每笔 64 页 × 4

    # 半截证翻得出来，导出只认四列
    证 = 导出半截证(签号)
    assert len(证) == 1
    assert set(证[0].keys()) == {"签号", "令号", "半截世代", "证号"}
    assert 证[0]["签号"] == 签号
    assert 证[0]["令号"] == "令001"
    assert 证[0]["半截世代"] == r["半截世代"]
    assert 证[0]["证号"] == r["证号"]

    # 摊开同时看五处
    五 = 五处对拍(签号)
    assert 五["核上半截证"][0]["证号"] == r["证号"]
    assert 五["半截证位亮"] is True            # 核上有半截证
    assert 五["鼓上令"]["态"] == "半写"        # 鼓上那截半写
    assert 五["鼓态"] == "半写"
    assert 五["孤儿张数"] == 0                 # 进程内断写尚未落孤儿笺
    assert 五["眉上可回写徽"] == "禁"          # 眉上徽禁跳
    assert 五["眉徽可回写"] is False
    assert 五["钉板还涂可回写"] is False       # 钉板不许再涂可回写
    assert 五["可回写真源"] is False

    # 闸门直打：无证不收束就强写 → 红
    con = connect()
    try:
        with pytest.raises(半胀错) as ei:
            守卫可回写(con, 签号=签号, 令号="令001")
        assert ei.value.code.startswith("半胀")
        assert ei.value.code == 码_半截未回滚
        assert "半截胀未回滚" in ei.value.msg
    finally:
        con.close()

    # 包入口强回写同样红，且一页宿页都不动
    assert 半胀环境.空闲页() == 4096
    with pytest.raises(半胀错) as ei2:
        半胀强回写(签号)
    assert ei2.value.code.startswith("半胀")
    assert 半胀环境.空闲页() == 4096

    # HTTP 路由口径：/api/半胀/强回写 红
    with TestClient(app) as c:
        resp = c.post("/api/半胀/强回写", json={"签号": 签号})
        body = resp.json()
        assert body["ok"] is False and body["红"] is True
        assert body["code"].startswith("半胀")
        assert "未回滚" in body["err"]
        # 五处接口同口径
        v = c.get(f"/api/半胀/五处?签号={签号}").json()
        assert v["眉徽可回写"] is False and v["钉板还涂可回写"] is False

    # 同票事务撤令收束
    u = 同票撤令(签号=签号)
    assert u["ok"] is True
    assert u["方式"] == "同票事务撤令"
    assert u["鼓态"] == "待写"
    assert u["废笔"] == 4
    assert u["证据保留"] is True

    五2 = 五处对拍(签号)
    assert 五2["鼓态"] == "待写"
    assert 五2["眉徽可回写"] is False  # 退回待写，没有真源
    # 半截证不删，半截世代最后带得出去
    证2 = 导出半截证(签号)
    assert len(证2) == 1
    assert 证2[0]["半截世代"] == r["半截世代"]
    assert 证2[0]["证号"] == r["证号"]

    # 交错再撤一次：幂等，不丢证
    u2 = 同票撤令(签号=签号)
    assert u2["ok"] and u2.get("已撤过") is True
    assert len(导出半截证(签号)) == 1
