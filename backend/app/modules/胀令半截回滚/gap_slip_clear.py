# -*- coding: utf-8 -*-
"""空桩接实 · gap_slip_clear.py · 缺口笺补记再清。

半截收束路径二：缺口笺补记再清。

廊里倒出的孤儿笺（挂不上胀令的缺口笺）先**补记**进缺口账
（``缺口补记`` 落一行，笺标 ``补``），把入笺水位补齐；
再**清**：笺移出孤儿廊（标 ``清``），本签活着的半截证收束为
``已补清``、墨笔改废、证卡与半截世代保留可翻。

与同票撤令互斥：若某令底已是 ``已撤``，而缺口笺仍指向那张令，
说明「同票只撤鼓、缺口笺已落」，令态与入笺水位拧花，抛
``半胀-E004``。交错调用靠条件更新幂等收束，半截世代始终翻得着。
"""
from __future__ import annotations

from app.db import connect, rows

from . import _ledger as L
from ._ledger import (
    半胀错,
    码_拧花,
    确保半胀表,
    签锁,
    现在,
    五处对拍,
)
from .orphan_slip_scan import 扫孤儿


def _关联活证(con, 签号: str, 孤儿: dict) -> tuple[str | None, str | None]:
    """把缺口笺关联到本签活着的半截证（按笺上令号优先，否则取最新活断）。"""
    令号 = 孤儿.get("令号")
    if 令号:
        b = rows(
            con,
            "SELECT 证号,半截世代 FROM 半胀令底 WHERE 令号=? AND 签号=?",
            (令号, 签号),
        )
        if b:
            return b[0]["证号"], b[0]["半截世代"]
    b = rows(
        con,
        "SELECT 证号,半截世代 FROM 半胀令底 WHERE 签号=? AND 态=? ORDER BY 记于 DESC LIMIT 1",
        (签号, L.底_开断),
    )
    if b:
        return b[0]["证号"], b[0]["半截世代"]
    return None, None


def 缺口补记再清(签号: str | None = None, 笺号: str | None = None,
                 注: str = "", con=None) -> dict:
    own = con is None
    if own:
        con = connect()
    确保半胀表(con)
    try:
        if not 签号:
            候选 = rows(con, "SELECT DISTINCT 签号 FROM 归还笺廊 WHERE 签号 IS NOT NULL")
            if 候选:
                签号 = 候选[0]["签号"]
            else:
                raise 半胀错("未指定签号，且廊中无带签号的笺", L.码_拒开)

        with 签锁(签号):
            return _补清内(con, 签号, 笺号, 注)
    finally:
        if own:
            con.close()


def _补清内(con, 签号: str, 笺号: str | None, 注: str) -> dict:
    孤儿 = 扫孤儿(签号, con)
    if 笺号:
        孤儿 = [o for o in 孤儿 if o["笺号"] == 笺号]
        if not 孤儿:
            # 指定笺已不在孤儿列：可能已清，幂等回报
            return {
                "ok": True, "已清过": True, "方式": "缺口笺补记再清",
                "签号": 签号, "笺号": 笺号, "补记": [], "清笺": [],
                "五处": 五处对拍(签号, con),
            }
    if not 孤儿:
        return {
            "ok": True, "已清过": True, "方式": "缺口笺补记再清",
            "签号": 签号, "补记": [], "清笺": [],
            "五处": 五处对拍(签号, con),
        }

    # 拧花闸：缺口笺指向一张已经同票撤掉的令 → 两路混走，即错
    for o in 孤儿:
        b = rows(con, "SELECT 态,令号 FROM 半胀令底 WHERE 令号=?", (o.get("令号"),))
        if b and b[0]["态"] == L.底_已撤:
            L.记错(con, 码_拧花, 签号, b[0]["令号"])
            con.commit()
            raise 半胀错(
                f"缺口笺 {o['笺号']} 指向已同票撤令的 {b[0]['令号']}："
                f"同票只撤鼓、缺口笺已落，令态与入笺水位拧花",
                码_拧花,
            )

    now = 现在()
    补记号: list[str] = []
    清笺号: list[str] = []
    收束证: list[str] = []

    # —— 补记：缺口笺入缺口账，笺先标「补」——
    for o in 孤儿:
        补号 = L.下一号(con, "缺口补记", "补")
        证号, 世代 = _关联活证(con, 签号, o)
        con.execute(
            """INSERT INTO 缺口补记(补号,签号,笺号,原令号,证号,半截世代,页数,态,注,记于)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (补号, 签号, o["笺号"], o.get("令号"), 证号, 世代,
             int(o.get("页数") or 0), "已补",
             注 or f"缺口笺 {o['笺号']} 补记入笺水位（{o.get('孤儿原因','')}）", now),
        )
        con.execute(
            "UPDATE 归还笺廊 SET 态='补', 来源='缺口补记' WHERE 笺号=?",
            (o["笺号"],),
        )
        补记号.append(补号)

    # —— 再清：收束本签活半截（证保留为「已补清」，世代仍可导出）——
    活底 = rows(
        con,
        "SELECT * FROM 半胀令底 WHERE 签号=? AND 态=? ORDER BY 记于 DESC",
        (签号, L.底_开断),
    )
    for b in 活底:
        con.execute(
            "UPDATE 半胀笔痕 SET 态='废' WHERE 令号=? AND 态='墨'", (b["令号"],)
        )
        残注 = f"缺口笺补记再清：{len(孤儿)} 张孤儿笺补记，半截 {b['半截世代']} 收束于{now}"
        con.execute(
            "UPDATE 半胀证 SET 态=?, 残注=CASE WHEN 残注='' THEN ? ELSE 残注||' | '||? END, 更新于=? "
            "WHERE 证号=? AND 态=?",
            (L.证_已补清, 残注, f"清于{now}", now, b["证号"], L.证_半截),
        )
        con.execute(
            "UPDATE 半胀令底 SET 态=?, 记于=? WHERE 令号=?",
            (L.底_已补清, now, b["令号"]),
        )
        收束证.append(b["证号"])

    # —— 清：补记完成，孤儿笺移出廊 ——
    for o in 孤儿:
        con.execute("UPDATE 归还笺廊 SET 态='清' WHERE 笺号=?", (o["笺号"],))
        清笺号.append(o["笺号"])

    con.commit()
    return {
        "ok": True,
        "方式": "缺口笺补记再清",
        "签号": 签号,
        "补记": 补记号,
        "补记笺": [o["笺号"] for o in 孤儿],
        "清笺": 清笺号,
        "收束证": 收束证,
        "证据保留": True,
        "五处": 五处对拍(签号, con),
    }


def 清半写残(签号: str | None = None) -> dict:
    """联调口径的「清半写残」：先倒孤儿，有缺口笺走补记再清；
    若无孤儿笺而只剩活半截（进程内断写那种），走同票撤令。"""
    孤儿 = 扫孤儿(签号) if 签号 else []
    if 孤儿:
        return 缺口补记再清(签号)
    from .cmd_tx_unwind import 同票撤令

    return 同票撤令(签号=签号)
