# -*- coding: utf-8 -*-
"""空桩接实 · cmd_tx_unwind.py · 同票事务撤令。

半截收束路径一：同票事务撤令。

一个提交点内把这张半截令的整条票退回：
- 胀缩鼓那截半写作废，令态退回 ``待写``；
- 半胀笔痕里的墨笔全部改 ``废``；
- 该令自己错盖的入笺撤回、挂着的待回写账撤掉（不留假可回写真源）；
- 半胀证 / 半胀令底 改 ``已撤``，但证卡与半截世代**保留可翻**
  （清残交错着做也翻得着）。

拧花即错：若缺口笺已经补记落地（缺口补记 / 来源=缺口补记），
或该令已回写齐账，就不许只撤鼓——抛 ``半胀-E004`` / ``半胀-E001``。
已走「缺口笺补记再清」的令也不得再走撤令（两条收束路不得混走）。
"""
from __future__ import annotations

from app.db import connect, rows

from . import _ledger as L
from ._ledger import (
    半胀错,
    码_拧花,
    码_半截未回滚,
    确保半胀表,
    签锁,
    现在,
    五处对拍,
)


def _找底(con, 签号=None, 令号=None, 证号=None, 半截世代=None):
    sql = "SELECT * FROM 半胀令底 WHERE 1=1"
    args: list = []
    if 签号:
        sql += " AND 签号=?"; args.append(签号)
    if 令号:
        sql += " AND 令号=?"; args.append(令号)
    if 证号:
        sql += " AND 证号=?"; args.append(证号)
    if 半截世代:
        sql += " AND 半截世代=?"; args.append(半截世代)
    sql += " ORDER BY 记于 DESC, 令号 DESC"
    return rows(con, sql, tuple(args))


def 同票撤令(签号: str | None = None, 令号: str | None = None,
             证号: str | None = None, 半截世代: str | None = None,
             原因: str = "", con=None) -> dict:
    own = con is None
    if own:
        con = connect()
    确保半胀表(con)
    try:
        底册 = _找底(con, 签号, 令号, 证号, 半截世代)
        if not 底册:
            raise 半胀错("无半截令底可撤（先开胀或灌 half_inf_torn 景）", 码_半截未回滚)
        if len(底册) > 1 and not (令号 or 证号 or 半截世代):
            raise 半胀错(
                f"该签有 {len(底册)} 笔半截，撤令须指定 令号/证号/半截世代 之一",
                码_半截未回滚,
            )
        b = 底册[0]
        签号 = 签号 or b["签号"]
        令号 = b["令号"]
        证号 = b["证号"]
        世代 = b["半截世代"]

        with 签锁(签号):
            return _撤令内(con, b, 签号, 令号, 证号, 世代, 原因)
    finally:
        if own:
            con.close()


def _撤令内(con, b, 签号, 令号, 证号, 世代, 原因) -> dict:
    # 幂等：已经撤过，原样回报（交错调用不丢证、不报错）
    if b["态"] == L.底_已撤:
        return {
            "ok": True, "已撤过": True, "方式": "同票事务撤令",
            "签号": 签号, "令号": 令号, "证号": 证号, "半截世代": 世代,
            "鼓态": "待写", "五处": 五处对拍(签号, con),
        }
    if b["态"] == L.底_已补清:
        raise 半胀错(
            f"{令号}/{世代} 已走缺口笺补记再清，两条收束路不得混走，不能再同票撤令",
            码_拧花,
        )
    if b["态"] == L.底_已结:
        raise 半胀错(
            f"{令号}/{世代} 八笔已全、证已结清，是正常成令，不得撤令",
            码_半截未回滚,
        )

    # —— 拧花前置闸：缺口笺已落，就不许只撤鼓 ——
    缺口 = rows(con, "SELECT 补号 FROM 缺口补记 WHERE 原令号=? LIMIT 1", (令号,))
    补笺 = rows(
        con,
        "SELECT 笺号 FROM 归还笺廊 WHERE 令号=? AND 来源='缺口补记' AND 态 IN ('补','清') LIMIT 1",
        (令号,),
    )
    if 缺口 or 补笺:
        L.记错(con, 码_拧花, 签号, 令号)
        con.commit()
        raise 半胀错(
            f"同票撤令遇缺口笺已落（{令号}）：只撤鼓会让令态与入笺水位拧花；"
            f"请改走 gap_slip_clear 缺口笺补记再清",
            码_拧花,
        )
    齐账 = rows(con, "SELECT 账号 FROM 可分账 WHERE 令号=? AND 态='齐' LIMIT 1", (令号,))
    if 齐账:
        raise 半胀错(f"{令号} 已有回写齐账 {齐账[0]['账号']}，不得撤令", 码_半截未回滚)

    # —— 同票事务：所有回退一笔提交 ——
    now = 现在()
    con.execute("UPDATE 胀缩鼓 SET 态='待写' WHERE 令号=?", (令号,))
    废笔 = con.execute(
        "UPDATE 半胀笔痕 SET 态='废' WHERE 令号=? AND 态='墨'", (令号,)
    ).rowcount
    残注 = f"同票撤令：{原因 or '半截胀未回滚'}；鼓上半写作废，令态退回待写，撤于{now}"
    con.execute(
        "UPDATE 半胀证 SET 态=?, 残注=CASE WHEN 残注='' THEN ? ELSE 残注||' | '||? END, 更新于=? "
        "WHERE 证号=?",
        (L.证_已撤, 残注, f"撤于{now}", now, 证号),
    )
    con.execute(
        "UPDATE 半胀令底 SET 态=?, 记于=? WHERE 令号=?",
        (L.底_已撤, now, 令号),
    )
    撤账 = con.execute(
        "UPDATE 可分账 SET 态='撤' WHERE 令号=? AND 态='待'", (令号,)
    ).rowcount
    # 本令自己错盖的入笺（gate 正常成令的来源是「胀令门」，撕裂景是「胀」）
    撤笺1 = con.execute(
        "UPDATE 归还笺廊 SET 态='撤' WHERE 令号=? AND 态='入' AND 来源 IN ('胀','胀令门')",
        (令号,),
    ).rowcount
    con.commit()

    return {
        "ok": True,
        "方式": "同票事务撤令",
        "签号": 签号,
        "令号": 令号,
        "证号": 证号,
        "半截世代": 世代,
        "鼓态": "待写",
        "废笔": 废笔,
        "撤账": 撤账,
        "撤笺": 撤笺1,
        "证据保留": True,
        "五处": 五处对拍(签号, con),
    }
