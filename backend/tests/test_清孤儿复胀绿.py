# -*- coding: utf-8 -*-
"""清孤儿再胀绿。

灌入 half_inf_torn 撕裂景（seed 备好 签号/令号/目标水位/停笔第4笔）：
orphan_slip_scan 按签号把那张挂不上令的孤儿笺倒出（笺002 / 令孤01）；
gap_slip_clear 走缺口笺补记再清；清干净后用 half_inflate_gate 再胀，
八笔全墨期望绿，宿侧回写成功，眉徽亮、钉板涂可回写。
"""
from __future__ import annotations

from app.modules.胀令半截回滚 import (
    备景,
    倒出孤儿,
    扫孤儿,
    缺口补记再清,
    开胀,
    五处对拍,
    导出半截证,
    半胀强回写,
    景_TORN,
    令腰笔序,
)
from app.db import connect, rows


def test_half_inf_torn灌进去半截证位亮(半胀环境):
    m = 备景(景_TORN)
    assert m["景"] == "half_inf_torn"
    # seed 备好的坐标
    assert m["签号"] == "签001"
    assert m["令号"] == "令001"
    assert m["目标水位"] == 512
    assert m["停笔"] == 令腰笔序 == 4
    assert m["总笔数"] == 8
    assert m["证号"] == "半证-TORN-G1"
    assert m["半截世代"] == "半胀世代-G1"
    assert m["孤儿笺号"] == ["笺002"]

    五 = 五处对拍("签001")
    assert 五["半截证位亮"] is True
    assert 五["核上半截证"][0] == {
        "签号": "签001", "令号": "令001",
        "半截世代": "半胀世代-G1", "证号": "半证-TORN-G1",
    }
    # 鼓上被错标成已成
    assert 五["鼓态"] == "成"
    # 但眉徽禁亮、钉板不许涂
    assert 五["眉徽可回写"] is False
    assert 五["钉板还涂可回写"] is False


def test_按签号倒出孤儿笺(半胀环境):
    备景(景_TORN)
    倒 = 倒出孤儿("签001")
    assert 倒["张数"] == 1
    o = 倒["孤儿笺"][0]
    assert o["笺号"] == "笺002"
    assert o["令号"] == "令孤01"
    assert o["签号"] == "签001"
    assert "鼓上无令" in o["孤儿原因"]
    # 不按签号也能倒，但按别的签号倒不到这张
    assert len(扫孤儿()) == 1
    assert 扫孤儿("签002") == []


def test_清孤儿后再胀看绿(半胀环境):
    备景(景_TORN)

    # 1) 倒孤儿
    assert 倒出孤儿("签001")["张数"] == 1

    # 2) 缺口笺补记再清
    c = 缺口补记再清("签001")
    assert c["ok"] is True
    assert c["方式"] == "缺口笺补记再清"
    assert c["补记"] and c["清笺"] == ["笺002"]
    assert c["收束证"] == ["半证-TORN-G1"]
    assert 倒出孤儿("签001")["张数"] == 0

    # 缺口账落了一行补记
    con = connect()
    try:
        补 = rows(con, "SELECT * FROM 缺口补记 WHERE 笺号='笺002'")
        assert len(补) == 1 and 补[0]["页数"] == 128 and 补[0]["态"] == "已补"
        廊 = rows(con, "SELECT 态,来源 FROM 归还笺廊 WHERE 笺号='笺002'")
        assert 廊[0]["态"] == "清" and 廊[0]["来源"] == "缺口补记"
        证 = rows(con, "SELECT 态 FROM 半胀证 WHERE 证号='半证-TORN-G1'")
        assert 证[0]["态"] == "已补清"  # 证不删，世代仍在
    finally:
        con.close()

    # 3) 半截世代仍翻得着（G1 带出）
    旧证 = [x for x in 导出半截证("签001") if x["证号"] == "半证-TORN-G1"]
    assert len(旧证) == 1
    assert set(旧证[0].keys()) == {"签号", "令号", "半截世代", "证号"}

    # 4) 残清干净再胀 → 新世代 G2、新令 令002，八笔全绿
    r = 开胀("签001")
    assert r["ok"] is True and r["断写"] is False
    assert r["令号"] == "令002"
    assert r["半截世代"] == "半胀世代-G2"
    assert r["停笔"] == 8
    assert r["页数"] == 512

    五 = 五处对拍("签001")
    assert 五["鼓态"] == "成"
    assert 五["孤儿张数"] == 0
    assert 五["眉徽可回写"] is True        # 绿了，徽才许亮
    assert 五["钉板还涂可回写"] is True    # 钉板才许涂
    assert 五["可回写真源"] is True

    # 5) 宿侧回写绿：空闲页 4096 + 512
    assert 半胀环境.空闲页() == 4096
    w = 半胀强回写("签001")
    assert w["ok"] is True, w
    assert w["已回写"] == 512
    assert w["空闲页"] == 4608
    assert w["囊衡核"]["通过"] is True
    assert 半胀环境.空闲页() == 4608

    # 6) 导出把两个半截世代都带出去，且只认四列
    导出 = 导出半截证("签001")
    assert [x["半截世代"] for x in 导出] == ["半胀世代-G1", "半胀世代-G2"]
    for x in 导出:
        assert set(x.keys()) == {"签号", "令号", "半截世代", "证号"}
