# -*- coding: utf-8 -*-
"""空桩接实 · orphan_slip_scan.py · 孤儿笺扫描。

对账从归还笺廊里那张挂不上任何胀令的孤儿笺开始。
按签号把孤儿笺「倒」出来：

- 笺上令号在胀缩鼓里根本没有对应令 → 孤儿；
- 鼓上有令但态是 待写/半写/胀中/撤（挂不上一张已成令）→ 孤儿；
- 已经补记/清/撤的笺不再算孤儿。

归还笺廊本身没有签号时，经 令号→胀缩鼓.签号 回挂；
新库与迁移后的老库都带 ``签号`` 列，可直接按签号倒出。
"""
from __future__ import annotations

from app.db import connect, rows

from ._ledger import 确保半胀表

# 这些态的笺已经被收束流程处理过，不再是廊里的孤儿
_已处理笺态 = ("补", "清", "撤", "废")
# 鼓上这些态的令不能作为笺的挂靠对象
_不可挂靠鼓态 = ("待写", "半写", "胀中", "撤")


def 扫孤儿(签号: str | None = None, con=None) -> list[dict]:
    """返回孤儿笺列表（dict 含 笺号/令号/签号/页数/态/来源/孤儿原因）。

    既可 ``扫孤儿("签001")`` 按签号倒，也可在事务里 ``扫孤儿("签001", con)``。
    """
    own = con is None
    if own:
        con = connect()
    确保半胀表(con)

    slips = rows(con, "SELECT * FROM 归还笺廊 ORDER BY 笺号")
    drums = {r["令号"]: r for r in rows(con, "SELECT * FROM 胀缩鼓")}

    out: list[dict] = []
    for s in slips:
        if s.get("态") in _已处理笺态:
            continue
        s签 = s.get("签号")
        d = drums.get(s["令号"])
        if not s签 and d is not None:
            s签 = d.get("签号")
        if 签号 and s签 != 签号:
            continue

        原因: list[str] = []
        if d is None:
            原因.append(f"鼓上无令 {s['令号']}，挂不上任何胀令")
        elif d.get("态") in _不可挂靠鼓态:
            原因.append(f"所挂令 {s['令号']} 鼓态为 {d.get('态')}，非已成令")
        if not 原因:
            continue

        out.append({
            "笺号": s["笺号"],
            "令号": s["令号"],
            "签号": s签 or (签号 or ""),
            "页数": s.get("页数"),
            "态": s.get("态"),
            "来源": s.get("来源") or "胀",
            "孤儿原因": "；".join(原因),
        })

    if own:
        con.close()
    return out


def 倒出孤儿(签号: str | None = None, con=None) -> dict:
    """按签号把孤儿笺倒出（脚本 / 接口 / 测试共用）。"""
    own = con is None
    if own:
        con = connect()
        确保半胀表(con)
    孤儿 = 扫孤儿(签号, con)
    if own:
        con.close()
    return {
        "ok": True,
        "签号": 签号 or "全部签",
        "张数": len(孤儿),
        "孤儿笺": 孤儿,
    }


def 孤儿张数(con, 签号: str) -> int:
    return len(扫孤儿(签号, con))
