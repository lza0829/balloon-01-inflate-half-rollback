from __future__ import annotations

import json

from app.db import connect, rows
from app.seed import 预置目录
from app.modules.胀令半截回滚._ledger import 半胀错, 守卫可回写, 安全五处


def _next(con, prefix: str, table: str) -> str:
    n = con.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"] + 1
    return f"{prefix}{n:03d}"


def 总览() -> dict:
    con = connect()
    out = {
        "宿页": rows(con, "SELECT * FROM 宿页仓 ORDER BY 仓号"),
        "囊签": rows(con, "SELECT * FROM 客机囊签 ORDER BY 签号"),
        "水位": rows(con, "SELECT * FROM 水位钉板 ORDER BY 钉号"),
        "胀缩": rows(con, "SELECT * FROM 胀缩鼓 ORDER BY 令号"),
        "归还": rows(con, "SELECT * FROM 归还笺廊 ORDER BY 笺号"),
        "可分": rows(con, "SELECT * FROM 可分账 ORDER BY 账号"),
        "空桩": [r["名"] for r in rows(con, "SELECT 名 FROM 空桩名录 ORDER BY 名")],
        "囊衡核": 囊衡核(con),
        "半胀": 安全五处(),
    }
    con.close()
    return out


def 囊衡核(con=None) -> dict:
    own = con is None
    if own:
        con = connect()
    签 = rows(con, "SELECT * FROM 客机囊签 WHERE 态 IN ('胀中','稳') ORDER BY 签号 DESC LIMIT 1")
    if not 签:
        签 = rows(con, "SELECT * FROM 客机囊签 ORDER BY 签号 DESC LIMIT 1")
    if not 签:
        out = {
            "通过": False,
            "原因": "无囊签",
            "水位已钉": False,
            "胀令已成": False,
            "归还已入": False,
            "可分已回写": False,
        }
        if own:
            con.close()
        return out
    签号 = 签[0]["签号"]
    钉 = rows(con, "SELECT * FROM 水位钉板 WHERE 签号=? AND 态='钉' ORDER BY 钉号 DESC LIMIT 1", (签号,))
    水位已钉 = bool(钉)
    令 = rows(con, "SELECT * FROM 胀缩鼓 WHERE 签号=? AND 态='成' ORDER BY 令号 DESC LIMIT 1", (签号,))
    胀令已成 = bool(令)
    归还已入 = False
    可分已回写 = False
    if 令:
        笺 = rows(con, "SELECT * FROM 归还笺廊 WHERE 令号=? AND 态='入'", (令[0]["令号"],))
        归还已入 = bool(笺)
    账 = rows(con, "SELECT * FROM 可分账 WHERE 签号=? AND 态='齐' ORDER BY 账号 DESC LIMIT 1", (签号,))
    可分已回写 = bool(账)
    通过 = 水位已钉 and 胀令已成 and 归还已入 and 可分已回写
    out = {
        "通过": 通过,
        "签号": 签号,
        "水位已钉": 水位已钉,
        "胀令已成": 胀令已成,
        "归还已入": 归还已入,
        "可分已回写": 可分已回写,
        "原因": "" if 通过 else "囊链未齐：需水位钉→胀令成→归还入→可分齐",
    }
    if own:
        con.close()
    return out


def 囊面卸净() -> dict:
    con = connect()
    for t in ("可分账", "归还笺廊", "胀缩鼓", "水位钉板", "客机囊签", "宿页仓"):
        con.execute(f"DELETE FROM {t}")
    # 半胀袋台账随囊面一起卸净（错码簿保留名录计数也无妨，这里一并清）
    for t in ("半胀笔痕", "缺口补记", "半胀证", "半胀令底", "半胀景种"):
        con.execute(f"DELETE FROM {t}")
    gen = int(con.execute("SELECT 值 FROM 元 WHERE 键='囊面世代'").fetchone()["值"]) + 1
    con.execute("UPDATE 元 SET 值=? WHERE 键='囊面世代'", (str(gen),))
    con.commit()
    con.close()
    return {"ok": True, "囊面世代": gen}


def 灌入宿页() -> dict:
    con = connect()
    if rows(con, "SELECT 1 FROM 宿页仓 LIMIT 1"):
        con.close()
        return {"ok": True, "msg": "宿页仓已在"}
    path = 预置目录() / "预置宿页.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    仓号 = "仓甲"
    con.execute(
        "INSERT INTO 宿页仓(仓号,总页,空闲页,态) VALUES (?,?,?,?)",
        (仓号, int(data["总页"]), int(data["空闲页"]), "开"),
    )
    con.commit()
    con.close()
    return {"ok": True, "仓号": 仓号, "空闲页": int(data["空闲页"])}


def 挂客机囊签() -> dict:
    con = connect()
    if rows(con, "SELECT 1 FROM 客机囊签 LIMIT 1"):
        con.close()
        return {"ok": True, "msg": "囊签已挂"}
    if not rows(con, "SELECT 1 FROM 宿页仓 WHERE 态='开' LIMIT 1"):
        con.close()
        return {"ok": False, "err": "无开态宿页仓"}
    path = 预置目录() / "预置客机.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for g in data:
        签号 = _next(con, "签", "客机囊签")
        con.execute(
            "INSERT INTO 客机囊签(签号,机号,名文,现囊页,态) VALUES (?,?,?,?,?)",
            (签号, g["机号"], g["名文"], int(g.get("现囊页", 0)), "闲"),
        )
        n += 1
    con.commit()
    con.close()
    return {"ok": True, "挂入": n}


def 钉目标水位(签号: str | None = None, 目标页: int = 512) -> dict:
    con = connect()
    if not 签号:
        签 = rows(con, "SELECT * FROM 客机囊签 ORDER BY 签号 LIMIT 1")
        if not 签:
            con.close()
            return {"ok": False, "err": "无囊签"}
        签号 = 签[0]["签号"]
    签 = rows(con, "SELECT * FROM 客机囊签 WHERE 签号=?", (签号,))
    if not 签:
        con.close()
        return {"ok": False, "err": "无此囊签"}
    钉号 = _next(con, "钉", "水位钉板")
    con.execute(
        "INSERT INTO 水位钉板(钉号,签号,目标页,态) VALUES (?,?,?,?)",
        (钉号, 签号, int(目标页), "钉"),
    )
    con.commit()
    con.close()
    return {"ok": True, "钉号": 钉号, "签号": 签号, "目标页": int(目标页)}


def 下发胀令(签号: str | None = None) -> dict:
    con = connect()
    if not 签号:
        签 = rows(con, "SELECT * FROM 客机囊签 WHERE 态 IN ('闲','稳') ORDER BY 签号 LIMIT 1")
        if not 签:
            签 = rows(con, "SELECT * FROM 客机囊签 ORDER BY 签号 LIMIT 1")
        if not 签:
            con.close()
            return {"ok": False, "err": "无囊签"}
        签号 = 签[0]["签号"]
    签 = rows(con, "SELECT * FROM 客机囊签 WHERE 签号=?", (签号,))
    if not 签:
        con.close()
        return {"ok": False, "err": "无此囊签"}
    钉 = rows(con, "SELECT * FROM 水位钉板 WHERE 签号=? AND 态='钉' ORDER BY 钉号 DESC LIMIT 1", (签号,))
    if not 钉:
        con.close()
        return {"ok": False, "err": "未钉水位，拒胀"}
    仓 = rows(con, "SELECT * FROM 宿页仓 WHERE 态='开' ORDER BY 仓号 LIMIT 1")
    if not 仓:
        con.close()
        return {"ok": False, "err": "无开态宿页仓"}
    目标 = int(钉[0]["目标页"])
    现 = int(签[0]["现囊页"])
    需 = max(0, 目标 - 现)
    if 需 <= 0:
        con.close()
        return {"ok": False, "err": "已达目标水位"}
    if int(仓[0]["空闲页"]) < 需:
        # 胀是客机吐页给宿主机：空闲不足不挡胀；这里用「可回收目标」语义：胀令要客机归还需页
        pass
    令号 = _next(con, "令", "胀缩鼓")
    con.execute(
        "INSERT INTO 胀缩鼓(令号,签号,方向,页数,态) VALUES (?,?,?,?,?)",
        (令号, 签号, "胀", 需, "成"),
    )
    con.execute("UPDATE 客机囊签 SET 态='胀中', 现囊页=? WHERE 签号=?", (现 + 需, 签号))
    笺号 = _next(con, "笺", "归还笺廊")
    con.execute(
        "INSERT INTO 归还笺廊(笺号,令号,签号,页数,态,来源) VALUES (?,?,?,?,?,?)",
        (笺号, 令号, 签号, 需, "入", "胀"),
    )
    账号 = _next(con, "账", "可分账")
    con.execute(
        "INSERT INTO 可分账(账号,签号,令号,可分页,已回写,态) VALUES (?,?,?,?,?,?)",
        (账号, 签号, 令号, 需, 0, "待"),
    )
    con.commit()
    con.close()
    return {"ok": True, "令号": 令号, "笺号": 笺号, "账号": 账号, "页数": 需}


def 宿侧可分回写(签号: str | None = None) -> dict:
    con = connect()
    if not 签号:
        账 = rows(con, "SELECT * FROM 可分账 WHERE 态='待' ORDER BY 账号 DESC LIMIT 1")
        if not 账:
            con.close()
            return {"ok": False, "err": "无可分待回写"}
        签号 = 账[0]["签号"]
        账号 = 账[0]["账号"]
        可分页 = int(账[0]["可分页"])
    else:
        账 = rows(con, "SELECT * FROM 可分账 WHERE 签号=? AND 态='待' ORDER BY 账号 DESC LIMIT 1", (签号,))
        if not 账:
            con.close()
            return {"ok": False, "err": "该签无可分待回写"}
        账号 = 账[0]["账号"]
        可分页 = int(账[0]["可分页"])
    # 半胀闸：砍半未回滚 / 证空令成 / 无证强写，一律红在这道闸前
    try:
        守卫可回写(con, 签号=签号, 账号=账号, 令号=账[0].get("令号"))
    except 半胀错 as e:
        con.close()
        return {"ok": False, "红": True, "code": e.code, "错码": e.code,
                "err": e.msg, "msg": e.msg}
    仓 = rows(con, "SELECT * FROM 宿页仓 WHERE 态='开' ORDER BY 仓号 LIMIT 1")
    if not 仓:
        con.close()
        return {"ok": False, "err": "无开态宿页仓"}
    新空闲 = int(仓[0]["空闲页"]) + 可分页
    con.execute("UPDATE 宿页仓 SET 空闲页=? WHERE 仓号=?", (新空闲, 仓[0]["仓号"]))
    con.execute("UPDATE 可分账 SET 已回写=?, 态='齐' WHERE 账号=?", (可分页, 账号))
    con.execute("UPDATE 客机囊签 SET 态='稳' WHERE 签号=?", (签号,))
    con.commit()
    核 = 囊衡核(con)
    con.close()
    return {"ok": True, "账号": 账号, "已回写": 可分页, "空闲页": 新空闲, "囊衡核": 核}


def 零一主链() -> dict:
    囊面卸净()
    a = 灌入宿页()
    b = 挂客机囊签()
    if not b.get("ok") and "err" in b:
        return b
    c = 钉目标水位(目标页=512)
    if not c.get("ok"):
        return c
    d = 下发胀令(c["签号"])
    if not d.get("ok"):
        return d
    e = 宿侧可分回写(c["签号"])
    return {"ok": True, "宿页": a, "囊签": b, "水位": c, "胀令": d, "回写": e, "囊衡核": e.get("囊衡核")}
