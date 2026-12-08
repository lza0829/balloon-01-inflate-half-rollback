# -*- coding: utf-8 -*-
"""空桩接实 · half_inflate_gate.py · 开胀门（带中腰断写）。

开胀与半截证同成败：开令那一笔事务里同时落
``胀缩鼓`` 令行、``半胀令底`` 篱笆和 ``半胀证`` 证卡——
这一步失败则三者全不立。

随后墨水一笔一笔落（每笔独立提交，笔痕可翻），
写到令腰（第 4 / 8 笔）按 ``断笔`` 停住并把鼓标成 ``半写``；
真实杀进程由 ``杀钩`` 在腰笔提交后触发（脚本用 SIGKILL 子进程）。

真双线程对撞：同签并发开胀，进程内签锁 + 库内「活半截唯一索引」
双保险，后到者失败闭（``半胀-E002``），绝不出两张活半截证。
"""
from __future__ import annotations

import json
import threading

from app.db import connect, rows

from . import _ledger as L
from ._ledger import (
    半胀错,
    码_双令争签,
    码_拒开,
    码_半截未回滚,
    令腰笔序,
    墨笔名,
    总笔数,
    确保半胀表,
    签锁,
    现在,
)


def _开令同事务(con, 签号: str, 令号: str, 证号: str, 世代: str,
                 目标页: int, 景: str = "gate") -> None:
    """开胀与半截证同成败：同一提交点，要么都立，要么都不立。"""
    now = 现在()
    con.execute(
        "INSERT INTO 胀缩鼓(令号,签号,方向,页数,态) VALUES (?,?,?,?,?)",
        (令号, 签号, "胀", 目标页, "胀中"),
    )
    con.execute(
        """INSERT INTO 半胀令底(令号,签号,证号,半截世代,态,停笔,总笔数,目标页,景,记于)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (令号, 签号, 证号, 世代, L.底_开断, 0, 总笔数, 目标页, 景, now),
    )
    con.execute(
        """INSERT INTO 半胀证(证号,签号,令号,半截世代,态,停笔,总笔数,目标页,停笔名,墨账,残注,景,创建于,更新于)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (证号, 签号, 令号, 世代, L.证_半截, 0, 总笔数, 目标页,
         "", "[]", "", 景, now, now),
    )
    con.commit()


def _有活半截(con, 签号: str):
    return rows(
        con,
        "SELECT * FROM 半胀令底 WHERE 签号=? AND 态=? ORDER BY 记于 DESC LIMIT 1",
        (签号, L.底_开断),
    )


def 开胀(签号: str, 目标页: int | None = None, 断笔: int | str | None = None,
         杀钩=None, con=None, 景: str = "gate") -> dict:
    """开一张胀令。

    - 不传 ``断笔``：八笔墨全走，成令、落笺、挂可分账、证结（绿）。
    - ``断笔=4``（或 ``"腰"``）：写到令腰停住，留半截证与半写鼓残，
      返回 ``断写=True`` 的撕裂报告（不抛异常，便于断言与翻证）。
    - ``杀钩(ctx)``：腰笔落墨提交后调用；真实杀进程钩子里自行
      ``os.kill(os.getpid(), SIGKILL)``，钩内抛出的异常照常上冒。
    """
    own = con is None
    if own:
        con = connect()
    确保半胀表(con)
    try:
        with 签锁(签号):
            return _开胀内(con, 签号, 目标页, 断笔, 杀钩, 景)
    finally:
        if own:
            con.close()


def _开胀内(con, 签号, 目标页, 断笔, 杀钩, 景) -> dict:
    签行 = rows(con, "SELECT * FROM 客机囊签 WHERE 签号=?", (签号,))
    if not 签行:
        raise 半胀错(f"无此囊签：{签号}", 码_拒开)
    签 = 签行[0]

    钉 = rows(
        con,
        "SELECT * FROM 水位钉板 WHERE 签号=? AND 态='钉' ORDER BY 钉号 DESC LIMIT 1",
        (签号,),
    )
    if not 钉:
        raise 半胀错(f"签 {签号} 未钉目标水位，拒开胀", 码_拒开)
    目标 = int(目标页 or 钉[0]["目标页"])
    现 = int(签["现囊页"] or 0)
    需 = max(0, 目标 - 现)
    if 需 <= 0:
        raise 半胀错(f"签 {签号} 已达目标水位 {目标}（现囊页 {现}），无需开胀", 码_拒开)

    # 双令争签：已有未收束半截，失败闭
    活 = _有活半截(con, 签号)
    if 活:
        b = 活[0]
        L.记错(con, 码_双令争签, 签号, b["令号"])
        con.commit()
        raise 半胀错(
            f"签 {签号} 已有未收束半截胀 {b['令号']}/{b['半截世代']}，"
            f"邻令对撞失败闭，不得再开",
            码_双令争签,
            {"已有令号": b["令号"], "已有证号": b["证号"], "半截世代": b["半截世代"]},
        )

    if 断笔 == "腰":
        断笔 = 令腰笔序
    断笔 = int(断笔) if 断笔 is not None else None
    if 断笔 is not None and not (1 <= 断笔 <= 总笔数):
        raise 半胀错(f"断笔序须在 1..{总笔数}，收到 {断笔}", 码_拒开)

    令号 = L.下一号(con, "胀缩鼓", "令")
    证号 = L.新证号(con)
    世代 = L.新世代(con, 签号)
    每笔 = 需 // 总笔数
    余 = 需 - 每笔 * 总笔数

    try:
        _开令同事务(con, 签号, 令号, 证号, 世代, 目标, 景)
    except Exception as e:  # 唯一索引等竞争：一律失败闭，且不留证
        con.rollback()
        if "UNIQUE" in str(e).upper():
            L.记错(con, 码_双令争签, 签号, 令号)
            con.commit()
            raise 半胀错(f"双线程对撞触发活证唯一闸，失败闭：{e}", 码_双令争签) from e
        raise

    墨账: list[dict] = []
    断点 = 断笔 if 断笔 is not None else 总笔数
    for i in range(1, 总笔数 + 1):
        页 = 每笔 + (余 if i == 总笔数 else 0)
        笔名 = 墨笔名[i - 1]
        now = 现在()
        con.execute(
            """INSERT INTO 半胀笔痕(证号,签号,令号,笔序,笔名,态,页数,记于)
               VALUES (?,?,?,?,?,?,?,?)""",
            (证号, 签号, 令号, i, 笔名, "墨", 页, now),
        )
        墨账.append({"笔": i, "名": 笔名, "页": 页})
        con.execute(
            "UPDATE 半胀证 SET 停笔=?, 停笔名=?, 墨账=?, 更新于=? WHERE 证号=?",
            (i, 笔名, json.dumps(墨账, ensure_ascii=False), now, 证号),
        )
        con.commit()  # 每笔墨水干透：进程被杀，腰笔证仍翻得着

        if i == 断点 and 断笔 is not None:
            # 令腰断写：鼓上那截半写落标，等收束
            con.execute("UPDATE 胀缩鼓 SET 态='半写' WHERE 令号=?", (令号,))
            con.commit()
            半写页 = sum(x["页"] for x in 墨账)
            ctx = {
                "签号": 签号,
                "令号": 令号,
                "证号": 证号,
                "半截世代": 世代,
                "停笔": i,
                "总笔数": 总笔数,
                "停笔名": 笔名,
                "半写页": 半写页,
                "目标页": 目标,
            }
            if 杀钩 is not None:
                杀钩(ctx)
            return {
                "ok": True,
                "断写": True,
                "杀点笔序": i,
                **ctx,
                "五处": L.五处对拍(签号, con),
            }

    # 八笔全墨 → 成令：鼓成、签进胀中、落归还笺、挂可分账、半截证结清
    now = 现在()
    con.execute("UPDATE 胀缩鼓 SET 态='成' WHERE 令号=?", (令号,))
    con.execute(
        "UPDATE 客机囊签 SET 态='胀中', 现囊页=? WHERE 签号=?",
        (现 + 需, 签号),
    )
    笺号 = L.下一号(con, "归还笺廊", "笺")
    con.execute(
        "INSERT INTO 归还笺廊(笺号,令号,签号,页数,态,来源) VALUES (?,?,?,?,?,?)",
        (笺号, 令号, 签号, 需, "入", "胀令门"),
    )
    账号 = L.下一号(con, "可分账", "账")
    con.execute(
        "INSERT INTO 可分账(账号,签号,令号,可分页,已回写,态) VALUES (?,?,?,?,0,'待')",
        (账号, 签号, 令号, 需),
    )
    con.execute(
        "UPDATE 半胀证 SET 态=?, 停笔=?, 停笔名=?, 墨账=?, 更新于=? WHERE 证号=?",
        (L.证_已结, 总笔数, 墨笔名[-1], json.dumps(墨账, ensure_ascii=False), now, 证号),
    )
    con.execute(
        "UPDATE 半胀令底 SET 态=?, 停笔=?, 记于=? WHERE 令号=?",
        (L.底_已结, 总笔数, now, 令号),
    )
    con.commit()
    return {
        "ok": True,
        "断写": False,
        "签号": 签号,
        "令号": 令号,
        "笺号": 笺号,
        "账号": 账号,
        "证号": 证号,
        "半截世代": 世代,
        "停笔": 总笔数,
        "总笔数": 总笔数,
        "目标水位": 目标,
        "页数": 需,
        "五处": L.五处对拍(签号, con),
    }


def 双线程对撞开胀(签号: str, 断笔: int | str | None = 令腰笔序,
                   线程数: int = 2) -> dict:
    """真双线程（或多线程）同时开同一签的胀令，验证失败闭。

    返回 ``成``（抢到的那一路）与 ``失败闭``（被闸住的各路），
    并回查活半截证数量，断言只有一张。
    """
    闸门 = threading.Barrier(线程数)
    结果: list[dict] = []
    结果锁 = threading.Lock()

    def 工人(idx: int) -> None:
        闸门.wait()
        try:
            r = 开胀(签号, 断笔=断笔)
            with 结果锁:
                结果.append({
                    "线程": idx, "成": True, "断写": bool(r.get("断写")),
                    "令号": r["令号"], "证号": r["证号"],
                    "半截世代": r["半截世代"],
                })
        except 半胀错 as e:
            with 结果锁:
                结果.append({"线程": idx, "成": False, "code": e.code, "err": e.msg})

    线程 = [threading.Thread(target=工人, args=(i,), name=f"半胀对撞-{i}")
            for i in range(线程数)]
    for t in 线程:
        t.start()
    for t in 线程:
        t.join(timeout=60)

    con = connect()
    确保半胀表(con)
    活证 = rows(con, "SELECT 证号,令号,半截世代 FROM 半胀证 WHERE 签号=? AND 态='半截'", (签号,))
    活底 = rows(con, "SELECT 令号 FROM 半胀令底 WHERE 签号=? AND 态='开断'", (签号,))
    con.close()

    成路 = [r for r in 结果 if r["成"]]
    闭路 = [r for r in 结果 if not r["成"]]
    return {
        "ok": len(成路) == 1 and len(闭路) == 线程数 - 1 and len(活证) == 1 and len(活底) == 1,
        "成路": 成路,
        "失败闭": 闭路,
        "活证": [dict(x) for x in 活证],
        "活底令": [x["令号"] for x in 活底],
        "说明": "真双线程对撞：一路开断留证，余路凭半胀-E002 失败闭",
    }
