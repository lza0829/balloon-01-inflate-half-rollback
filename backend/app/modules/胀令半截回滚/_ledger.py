# -*- coding: utf-8 -*-
"""半胀袋 · 核账底座。

本袋只装「胀令写到中腰被杀 / 半截证 / 同票撤令 / 缺口笺补记再清 /
孤儿笺倒出」这一条线。四只路由桩——
``half_inflate_gate``、``cmd_tx_unwind``、``gap_slip_clear``、
``orphan_slip_scan``——共用这里的台账、错码与可回写闸门。

钉死的正确性：砍半之后，该令不得再被当作可回写真源；
证空却令仍成，整笔错，错码前缀一律「半胀」。
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Any

from app.db import connect, rows

# ---- 错码（前缀：半胀）-------------------------------------------------
错误前缀 = "半胀"
码_半截未回滚 = "半胀-E001"  # 半截胀未回滚
码_双令争签 = "半胀-E002"    # 真双线程对撞，失败闭
码_证空令成 = "半胀-E003"    # 证空却令仍成
码_拧花 = "半胀-E004"        # 同票只撤鼓、缺口笺已落，令态与入笺水位拧花
码_拒开 = "半胀-E000"        # 开胀前置不满足（无签 / 未钉水 / 已达水位）

错码名录 = [
    (码_半截未回滚, "半截胀未回滚"),
    (码_双令争签, "双令争签对撞失败闭"),
    (码_证空令成, "证空却令仍成，整笔错"),
    (码_拧花, "撤鼓落笺拧花"),
    (码_拒开, "开胀前置不满足"),
]

# ---- 墨水笔序：八笔，令腰停在第四笔 -------------------------------------
总笔数 = 8
令腰笔序 = 4
墨笔名 = [
    "起笔开令",
    "落鼓第一墨",
    "截页第二墨",
    "令腰半墨",
    "过腰第三墨",
    "截页第四墨",
    "收笔封痕",
    "成令全墨",
]

# 半截证 / 令底状态
证_半截 = "半截"
证_已撤 = "已撤"
证_已补清 = "已补清"
证_已结 = "已结"
证_归空 = "归空"
证_抽走 = "抽走"

底_开断 = "开断"
底_已撤 = "已撤"
底_已补清 = "已补清"
底_已结 = "已结"
底_证失 = "证失"
底_扭花 = "扭花"

阻断底态 = {底_开断,底_证失,底_扭花,底_已撤}


class 半胀错(Exception):
    """半胀袋业务错；``code`` 永远以「半胀」开头。"""

    def __init__(self, msg: str = "半截胀未回滚", code: str = 码_半截未回滚,
                 payload: dict[str, Any] | None = None):
        self.code = code
        self.错码 = code
        self.msg = msg
        self.payload = payload or {}
        super().__init__(f"[{code}] {msg}")


# ---- 进程内串行锁（跨进程靠 SQLite 唯一索引 + 事务）----------------------
_全局锁 = threading.RLock()
_签锁表: dict[str, threading.Lock] = {}


def 签锁(签号: str) -> threading.Lock:
    with _全局锁:
        lk = _签锁表.get(签号)
        if lk is None:
            lk = threading.Lock()
            _签锁表[签号] = lk
        return lk


def 现在() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---- 台账 DDL -----------------------------------------------------------
半胀DDL = """
CREATE TABLE IF NOT EXISTS 半胀证(
  证号 TEXT PRIMARY KEY,
  签号 TEXT NOT NULL,
  令号 TEXT NOT NULL,
  半截世代 TEXT NOT NULL,
  态 TEXT NOT NULL DEFAULT '半截',
  停笔 INTEGER NOT NULL DEFAULT 0,
  总笔数 INTEGER NOT NULL DEFAULT 8,
  目标页 INTEGER DEFAULT 0,
  停笔名 TEXT DEFAULT '',
  墨账 TEXT DEFAULT '[]',
  残注 TEXT DEFAULT '',
  景 TEXT DEFAULT '',
  创建于 TEXT DEFAULT '',
  更新于 TEXT DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS 半胀证_活证唯一
  ON 半胀证(签号) WHERE 态='半截';
CREATE TABLE IF NOT EXISTS 半胀令底(
  令号 TEXT PRIMARY KEY,
  签号 TEXT NOT NULL,
  证号 TEXT NOT NULL,
  半截世代 TEXT NOT NULL,
  态 TEXT NOT NULL DEFAULT '开断',
  停笔 INTEGER NOT NULL DEFAULT 0,
  总笔数 INTEGER NOT NULL DEFAULT 8,
  目标页 INTEGER DEFAULT 0,
  景 TEXT DEFAULT '',
  记于 TEXT DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS 半胀令底_活断唯一
  ON 半胀令底(签号) WHERE 态='开断';
CREATE TABLE IF NOT EXISTS 半胀笔痕(
  痕号 INTEGER PRIMARY KEY AUTOINCREMENT,
  证号 TEXT, 签号 TEXT, 令号 TEXT,
  笔序 INTEGER, 笔名 TEXT, 态 TEXT, 页数 INTEGER, 记于 TEXT
);
CREATE TABLE IF NOT EXISTS 缺口补记(
  补号 TEXT PRIMARY KEY,
  签号 TEXT NOT NULL, 笺号 TEXT, 原令号 TEXT,
  证号 TEXT, 半截世代 TEXT, 页数 INTEGER DEFAULT 0,
  态 TEXT DEFAULT '已补', 注 TEXT DEFAULT '', 记于 TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 半胀错码(
  码 TEXT PRIMARY KEY, 名 TEXT NOT NULL, 计数 INTEGER DEFAULT 0,
  最近签号 TEXT, 最近令号 TEXT, 记于 TEXT
);
CREATE TABLE IF NOT EXISTS 半胀景种(
  景 TEXT PRIMARY KEY, 签号 TEXT, 令号 TEXT, 目标页 INTEGER,
  停笔 INTEGER, 总笔数 INTEGER, 证号 TEXT, 半截世代 TEXT,
  孤儿笺号 TEXT, 备注 TEXT
);
"""


def _补列(con, table: str, col: str, decl: str) -> None:
    cols = {r["name"] for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def 确保半胀表(con) -> None:
    con.executescript(半胀DDL)
    # 老库平滑补列（新库 DDL 已含；这里双保险）
    _补列(con, "归还笺廊", "签号", "TEXT")
    _补列(con, "归还笺廊", "来源", "TEXT DEFAULT '胀'")
    _补列(con, "可分账", "令号", "TEXT")
    for code, name in 错码名录:
        con.execute(
            "INSERT OR IGNORE INTO 半胀错码(码,名,计数,记于) VALUES (?,?,0,?)",
            (code, name, 现在()),
        )
    con.commit()


def 记错(con, code: str, 签号: str | None = None, 令号: str | None = None) -> None:
    name = dict(错码名录).get(code, code)
    con.execute(
        """INSERT INTO 半胀错码(码,名,计数,最近签号,最近令号,记于)
           VALUES (?,?,1,?,?,?)
           ON CONFLICT(码) DO UPDATE SET
             计数=计数+1, 最近签号=excluded.最近签号,
             最近令号=excluded.最近令号, 记于=excluded.记于""",
        (code, name, 签号, 令号, 现在()),
    )


def 错码簿(con=None) -> list[dict]:
    own = con is None
    if own:
        con = connect()
        确保半胀表(con)
    out = rows(con, "SELECT 码,名,计数,最近签号,最近令号,记于 FROM 半胀错码 ORDER BY 码")
    if own:
        con.close()
    return out


# ---- 编号（与 service._next 同口径：COUNT+1）-----------------------------
def 下一号(con, table: str, prefix: str) -> str:
    n = con.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"] + 1
    return f"{prefix}{n:03d}"


def 新证号(con) -> str:
    return 下一号(con, "半胀证", "半证-")


def 新世代(con, 签号: str) -> str:
    n = con.execute(
        "SELECT COUNT(*) AS c FROM 半胀令底 WHERE 签号=?", (签号,)
    ).fetchone()["c"] + 1
    return f"半胀世代-G{n}"


# ---- 导出：只认 签号、令号、半截世代、证号 -------------------------------
导出列 = ["签号", "令号", "半截世代", "证号"]


def 导出半截证(签号: str | None = None, con=None) -> list[dict]:
    own = con is None
    if own:
        con = connect()
        确保半胀表(con)
    sql = "SELECT 签号,令号,半截世代,证号 FROM 半胀证"
    args: tuple = ()
    if 签号:
        sql += " WHERE 签号=?"
        args = (签号,)
    sql += " ORDER BY rowid"
    out = [{k: r[k] for k in 导出列} for r in rows(con, sql, args)]
    if own:
        con.close()
    return out


def 导出半截证JSON(签号: str | None = None) -> str:
    return json.dumps(导出半截证(签号), ensure_ascii=False, indent=2)


# ---- 拧花 / 证空令成 检测 -----------------------------------------------
def 检测拧花(con, 签号: str | None = None, 令号: str | None = None) -> list[dict]:
    """把五处摊开后，找出整笔错与拧花。返回问题清单（空=未发现矛盾）。"""
    问题: list[dict] = []
    sql = "SELECT * FROM 半胀令底"
    args: list = []
    if 签号:
        sql += " WHERE 签号=?"
        args.append(签号)
    if 令号:
        sql += " AND 令号=?" if 签号 else " WHERE 令号=?"
        args.append(令号)
    sql += " ORDER BY 记于, 令号"
    for b in rows(con, sql, tuple(args)):
        c = rows(con, "SELECT * FROM 半胀证 WHERE 证号=?", (b["证号"],))
        cert = c[0] if c else None
        d = rows(con, "SELECT * FROM 胀缩鼓 WHERE 令号=?", (b["令号"],))
        drum = d[0] if d else None
        补 = rows(con, "SELECT 1 AS x FROM 缺口补记 WHERE 原令号=? LIMIT 1", (b["令号"],))
        补笺 = rows(
            con,
            "SELECT 1 AS x FROM 归还笺廊 WHERE 令号=? AND 来源='缺口补记' AND 态 IN ('补','清') LIMIT 1",
            (b["令号"],),
        )
        if b["态"] in (底_开断, 底_证失, 底_扭花):
            证失 = cert is None or cert["态"] in (证_归空, 证_抽走)
            if 证失 and drum is not None and drum["态"] == "成":
                问题.append({
                    "码": 码_证空令成,
                    "消息": f"证空却令仍成：{b['签号']} {b['令号']} 鼓上标成，半截证 {b['证号']} 已空/被抽",
                    "签号": b["签号"], "令号": b["令号"], "证号": b["证号"],
                    "半截世代": b["半截世代"],
                })
            elif 证失:
                问题.append({
                    "码": 码_半截未回滚,
                    "消息": f"半截证失而令未收束：{b['签号']} {b['令号']} {b['半截世代']}",
                    "签号": b["签号"], "令号": b["令号"], "证号": b["证号"],
                    "半截世代": b["半截世代"],
                })
        if b["态"] == 底_已撤 and drum is not None and drum["态"] in ("成", "胀中", "半写"):
            问题.append({
                "码": 码_拧花,
                "消息": f"同票已撤令底，鼓上却仍是 {drum['态']}：{b['令号']} 令态未退回待写",
                "签号": b["签号"], "令号": b["令号"], "证号": b["证号"],
                "半截世代": b["半截世代"],
            })
        if b["态"] == 底_已撤 and (补 or 补笺):
            问题.append({
                "码": 码_拧花,
                "消息": f"同票只撤鼓、缺口笺已落：{b['令号']} 令态与入笺水位拧花",
                "签号": b["签号"], "令号": b["令号"], "证号": b["证号"],
                "半截世代": b["半截世代"],
            })
    return 问题


# ---- 可回写真源闸门（fail-closed）--------------------------------------
def 判可回写(con, 签号: str | None, 令号: str | None = None) -> tuple[bool, str | None, str]:
    """返回 (是否可作可回写真源, 错码, 原因)。任何半截未收束都判 False。"""
    if not 令号 and 签号:
        b = rows(
            con,
            "SELECT * FROM 半胀令底 WHERE 签号=? ORDER BY 记于 DESC, 令号 DESC LIMIT 1",
            (签号,),
        )
        if b:
            令号 = b[0]["令号"]
    if 令号:
        b = rows(con, "SELECT * FROM 半胀令底 WHERE 令号=?", (令号,))
        if b:
            b = b[0]
            if b["态"] in 阻断底态:
                拧 = [t for t in 检测拧花(con, b["签号"], b["令号"]) if t["码"] in (码_证空令成, 码_拧花)]
                if 拧:
                    return False, 拧[0]["码"], 拧[0]["消息"]
                return False, 码_半截未回滚, (
                    f"半截胀未回滚：{b['签号']} {b['令号']} 世代{b['半截世代']} "
                    f"底态={b['态']}，砍半后不得再当可回写真源"
                )
    return True, None, ""


def 守卫可回写(con, 签号: str | None = None, 账号: str | None = None,
               令号: str | None = None) -> bool:
    """回写前唯一闸门；不放行就记错码并抛 ``半胀错``。"""
    if 账号 and not 令号:
        a = rows(con, "SELECT * FROM 可分账 WHERE 账号=?", (账号,))
        if a:
            账号行 = a[0]
            令号 = 令号 or 账号行.get("令号")
            签号 = 签号 or 账号行["签号"]
    ok, code, reason = 判可回写(con, 签号, 令号)
    if not ok:
        记错(con, code or 码_半截未回滚, 签号, 令号)
        con.commit()
        raise 半胀错(reason or "半截胀未回滚", code or 码_半截未回滚)
    return True


def 半胀强回写(签号: str | None = None, 账号: str | None = None) -> dict:
    """对外的「强回写」入口：先过半截闸，再走宿侧可分回写。"""
    from app import service  # 延迟导入，避免包初始化循环

    con = connect()
    确保半胀表(con)
    try:
        守卫可回写(con, 签号=签号, 账号=账号)
    finally:
        con.close()
    return service.宿侧可分回写(签号)


# ---- 五处同看 -----------------------------------------------------------
def 五处对拍(签号: str | None = None, con=None) -> dict:
    """摊开时同时看五处：核上半截证 / 鼓上令态 / 廊里孤儿 / 眉上徽 / 钉板涂面。"""
    from app.modules.胀令半截回滚.orphan_slip_scan import 扫孤儿  # 避免循环导入

    own = con is None
    if own:
        con = connect()
    确保半胀表(con)

    if not 签号:
        r = rows(con, "SELECT 签号 FROM 半胀令底 ORDER BY 记于 DESC, 令号 DESC LIMIT 1")
        if not r:
            r = rows(con, "SELECT 签号 FROM 客机囊签 ORDER BY 签号 LIMIT 1")
        签号 = r[0]["签号"] if r else None

    证册 = rows(con, "SELECT * FROM 半胀证 WHERE 签号=? ORDER BY 创建于, 证号", (签号,)) if 签号 else []
    底册 = rows(con, "SELECT * FROM 半胀令底 WHERE 签号=? ORDER BY 记于, 令号", (签号,)) if 签号 else []
    焦点底 = 底册[-1] if 底册 else None
    焦点令 = 焦点底["令号"] if 焦点底 else None

    鼓 = None
    if 焦点令:
        d = rows(con, "SELECT * FROM 胀缩鼓 WHERE 令号=?", (焦点令,))
        鼓 = d[0] if d else None
    if 鼓 is None and 签号:
        d = rows(con, "SELECT * FROM 胀缩鼓 WHERE 签号=? ORDER BY 令号 DESC LIMIT 1", (签号,))
        if d:
            鼓 = d[0]
            焦点令 = 鼓["令号"]

    孤儿 = 扫孤儿(签号, con) if 签号 else []
    拧 = 检测拧花(con, 签号) if 签号 else []
    活证 = [c for c in 证册 if c["态"] == 证_半截]
    有活半截 = bool(活证) or any(b["态"] == 底_开断 for b in 底册)
    矛盾 = [t for t in 拧 if t["码"] in (码_证空令成, 码_拧花)]

    真源, gcode, greason = 判可回写(con, 签号, 焦点令)
    眉徽亮 = (
        bool(签号)
        and not 有活半截
        and not 矛盾
        and bool(鼓)
        and 鼓["态"] == "成"
        and 真源
    )

    钉 = rows(con, "SELECT * FROM 水位钉板 WHERE 签号=? AND 态='钉' ORDER BY 钉号", (签号,)) if 签号 else []
    钉板涂面 = [
        {"钉号": d["钉号"], "签号": d["签号"], "目标页": d["目标页"], "涂可回写": bool(眉徽亮)}
        for d in 钉
    ]

    错码集 = sorted({t["码"] for t in 拧} | ({gcode} if (gcode and not 眉徽亮) else set()))
    return {
        "签号": 签号,
        # 第一处 · 囊衡核：半截证栏（只认四列）
        "核上半截证": [{k: c[k] for k in 导出列} for c in 证册],
        "核证明细": 证册,
        "半截证位亮": bool(活证),
        # 第二处 · 胀缩鼓
        "鼓上令": {"令号": 焦点令, "态": 鼓["态"]} if 鼓 else None,
        "鼓态": 鼓["态"] if 鼓 else None,
        # 第三处 · 归还笺廊
        "廊孤儿": 孤儿,
        "孤儿张数": len(孤儿),
        # 第四处 · 囊眉首可回写徽（fail-closed：无半截证/有矛盾时禁亮）
        "眉上可回写徽": "亮" if 眉徽亮 else "禁",
        "眉徽可回写": bool(眉徽亮),
        # 第五处 · 水位钉板涂面
        "钉板涂面": 钉板涂面,
        "钉板还涂可回写": any(x["涂可回写"] for x in 钉板涂面),
        # 总账
        "可回写真源": bool(眉徽亮),
        "有活半截": 有活半截,
        "拧花": 拧,
        "错码": 错码集,
        "判词": greason if not 眉徽亮 else "",
        "五处齐正": (not 有活半截 and not 矛盾 and not 拧 and not 孤儿),
    }


def 安全五处(签号: str | None = None) -> dict:
    try:
        return 五处对拍(签号)
    except Exception as e:  # 总览接口永不因半胀袋拖垮
        return {"ok": False, "err": f"半胀五处不可用：{e}"}


# ---- 证被抽走 / 证归空（撕裂模拟，供测试与脚本）--------------------------
def 归空半截证(证号: str, con=None) -> dict:
    """证归空：把半截证卡从核上抽除（证位变空）；令底仍留痕，闸门照样闭。"""
    own = con is None
    if own:
        con = connect()
        确保半胀表(con)
    cur = con.execute("DELETE FROM 半胀证 WHERE 证号=?", (证号,))
    con.commit()
    if own:
        con.close()
    return {"ok": True, "证号": 证号, "归空张数": cur.rowcount}


def 抽走半截证(证号: str, con=None) -> dict:
    """证被抽走还强写的前置：删证卡并把令底标成「证失」。"""
    own = con is None
    if own:
        con = connect()
        确保半胀表(con)
    cur = con.execute("DELETE FROM 半胀证 WHERE 证号=?", (证号,))
    con.execute(
        "UPDATE 半胀令底 SET 态=? WHERE 证号=? AND 态=?",
        (底_证失, 证号, 底_开断),
    )
    con.commit()
    if own:
        con.close()
    return {"ok": True, "证号": 证号, "抽走张数": cur.rowcount, "令底态": 底_证失}


# ---- 种子景：half_inf_ok（正例）/ half_inf_torn（撕裂）------------------
景_OK = "half_inf_ok"
景_TORN = "half_inf_torn"
景名录 = (景_OK, 景_TORN)


def _墨账(停笔: int) -> list[dict]:
    return [{"笔": i, "名": 墨笔名[i - 1], "页": 64} for i in range(1, 停笔 + 1)]


def 清空半胀面(con) -> None:
    for t in ("半胀笔痕", "缺口补记", "半胀证", "半胀令底", "半胀景种"):
        con.execute(f"DELETE FROM {t}")
    for t in ("可分账", "归还笺廊", "胀缩鼓", "水位钉板", "客机囊签", "宿页仓"):
        con.execute(f"DELETE FROM {t}")
    con.execute("INSERT OR IGNORE INTO 元(键,值) VALUES ('囊面世代','0')")
    con.execute("UPDATE 元 SET 值='0' WHERE 键='囊面世代'")


def 备景(景: str = 景_TORN, con=None) -> dict:
    """备好签号、令号、目标水位，并记下墨水停在第几笔。"""
    if 景 not in 景名录:
        raise ValueError(f"未知景：{景}；只认 {景名录}")
    own = con is None
    if own:
        con = connect()
    确保半胀表(con)
    清空半胀面(con)
    now = 现在()

    签号, 令号, 钉号, 账号 = "签001", "令001", "钉001", "账001"
    目标页, 总笔, 每笔 = 512, 总笔数, 64
    证号 = "半证-OK-G1" if 景 == 景_OK else "半证-TORN-G1"
    世代 = "半胀世代-G1"

    con.execute(
        "INSERT INTO 宿页仓(仓号,总页,空闲页,态) VALUES (?,?,?,?)",
        ("仓甲", 8192, 4096, "开"),
    )
    con.execute(
        "INSERT INTO 客机囊签(签号,机号,名文,现囊页,态) VALUES (?,?,?,?,?)",
        (签号, "机甲", "账库客机·半胀景", 目标页 if 景 == 景_OK else 0,
         "胀中"),
    )
    con.execute(
        "INSERT INTO 水位钉板(钉号,签号,目标页,态) VALUES (?,?,?,?)",
        (钉号, 签号, 目标页, "钉"),
    )

    if 景 == 景_TORN:
        停笔 = 令腰笔序
        # 错盖的送货章：鼓上把半截令标成已成
        con.execute(
            "INSERT INTO 胀缩鼓(令号,签号,方向,页数,态) VALUES (?,?,?,?,?)",
            (令号, 签号, "胀", 目标页, "成"),
        )
        # 同票错盖的入笺（挂在这个被错标成成的令上）
        con.execute(
            "INSERT INTO 归还笺廊(笺号,令号,签号,页数,态,来源) VALUES (?,?,?,?,?,?)",
            ("笺001", 令号, 签号, 目标页, "入", "胀"),
        )
        # 真正的孤儿笺：令号「令孤01」在鼓上根本没有这张令
        con.execute(
            "INSERT INTO 归还笺廊(笺号,令号,签号,页数,态,来源) VALUES (?,?,?,?,?,?)",
            ("笺002", "令孤01", 签号, 128, "入", "胀"),
        )
        # 假可回写真源：账已挂待回写
        con.execute(
            "INSERT INTO 可分账(账号,签号,令号,可分页,已回写,态) VALUES (?,?,?,?,?,?)",
            (账号, 签号, 令号, 目标页, 0, "待"),
        )
        底态, 证态 = 底_开断, 证_半截
        孤儿 = ["笺002"]
        备注 = "撕裂景：墨水停在令腰第4笔，鼓却标成，孤儿笺笺002挂不上令"
    else:
        停笔 = 总笔
        con.execute(
            "INSERT INTO 胀缩鼓(令号,签号,方向,页数,态) VALUES (?,?,?,?,?)",
            (令号, 签号, "胀", 目标页, "成"),
        )
        con.execute(
            "INSERT INTO 归还笺廊(笺号,令号,签号,页数,态,来源) VALUES (?,?,?,?,?,?)",
            ("笺001", 令号, 签号, 目标页, "入", "胀令门"),
        )
        con.execute(
            "INSERT INTO 可分账(账号,签号,令号,可分页,已回写,态) VALUES (?,?,?,?,?,?)",
            (账号, 签号, 令号, 目标页, 0, "待"),
        )
        底态, 证态 = 底_已结, 证_已结
        孤儿 = []
        备注 = "正例景：八笔墨全，令成笺入账待回写，半截世代已结清"

    墨账 = _墨账(停笔)
    con.execute(
        """INSERT INTO 半胀令底(令号,签号,证号,半截世代,态,停笔,总笔数,目标页,景,记于)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (令号, 签号, 证号, 世代, 底态, 停笔, 总笔, 目标页, 景, now),
    )
    con.execute(
        """INSERT INTO 半胀证(证号,签号,令号,半截世代,态,停笔,总笔数,目标页,停笔名,墨账,残注,景,创建于,更新于)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (证号, 签号, 令号, 世代, 证态, 停笔, 总笔, 目标页,
         墨笔名[停笔 - 1], json.dumps(墨账, ensure_ascii=False), "", 景, now, now),
    )
    for i in range(1, 停笔 + 1):
        con.execute(
            """INSERT INTO 半胀笔痕(证号,签号,令号,笔序,笔名,态,页数,记于)
               VALUES (?,?,?,?,?,?,?,?)""",
            (证号, 签号, 令号, i, 墨笔名[i - 1], "墨", 每笔, now),
        )
    con.execute(
        """INSERT INTO 半胀景种(景,签号,令号,目标页,停笔,总笔数,证号,半截世代,孤儿笺号,备注)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (景, 签号, 令号, 目标页, 停笔, 总笔, 证号, 世代, ",".join(孤儿), 备注),
    )
    con.commit()
    manifest = {
        "景": 景,
        "签号": 签号,
        "令号": 令号,
        "目标水位": 目标页,
        "钉号": 钉号,
        "账号": 账号,
        "停笔": 停笔,
        "总笔数": 总笔,
        "停笔名": 墨笔名[停笔 - 1],
        "证号": 证号,
        "半截世代": 世代,
        "孤儿笺号": 孤儿,
        "墨水笔账": 墨账,
        "备注": 备注,
    }
    if own:
        con.close()
    return {"ok": True, **manifest}
