# -*- coding: utf-8 -*-
"""test_半胀联调双入口.py · 真双线程对撞失败闭 + 两个命名脚本的子进程冒烟。

覆盖任务里两条「最后一公里」：

1. ``双线程对撞开胀`` 走真实 OS 线程 + Barrier 同点开胀：同签必须恰好
   一路抢到（留一张活半截证/一道活断篱笆），余路凭 ``半胀-E002``
   失败闭，绝不出两张活证；三线程同理。
2. 邻签（签002）另开自己的满笔胀令并转绿，碰不得签001 的半截证号。
3. ``scripts/胀令写杀双入口.py`` 的 ``内杀`` 与 ``真杀`` 两个入口以
   子进程方式跑通，退出码 0 且关键红/绿标记齐全（真杀验到 worker
   returncode=-9）。
4. ``scripts/半截证残注.py`` 子进程自动灌 half_inf_torn、落残注，
   打印四列与 ``半胀-E001`` 口径。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import service
from app.db import connect, rows
from app.modules.胀令半截回滚 import (
    五处对拍,
    导出半截证,
    同票撤令,
    开胀,
    双线程对撞开胀,
    备景,
    景_OK,
    缺口补记再清,
    半胀错,
)

BACKEND = Path(__file__).resolve().parents[1]
WORKSPACE = BACKEND.parent
脚本_写杀 = BACKEND / "scripts" / "胀令写杀双入口.py"
脚本_残注 = BACKEND / "scripts" / "半截证残注.py"
FIXTURES = WORKSPACE / "fixtures"

四列 = {"签号", "令号", "半截世代", "证号"}


def _子进程环境(数据目录: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["数据目录"] = str(数据目录)
    env["预置目录"] = str(FIXTURES)
    # 保证中文输出在任何 locale 下都按 UTF-8 编解码
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


# ---------------------------------------------------------------------------
# 真双线程对撞
# ---------------------------------------------------------------------------


def test_真双线程对撞同签必须失败闭(半胀环境):
    签号, _ = 半胀环境.挂签钉水(目标页=512)
    assert 签号 == "签001"

    r = 双线程对撞开胀(签号, 断笔=4, 线程数=2)

    assert r["ok"] is True, r
    # 恰好一路抢到，且抢中的是令腰断写那一路
    assert len(r["成路"]) == 1
    成 = r["成路"][0]
    assert 成["成"] is True and 成["断写"] is True
    assert 成["令号"] == "令001"
    assert 成["半截世代"] == "半胀世代-G1"
    assert 成["证号"] == "半证-001"
    # 另一路必须失败闭，错码前缀「半胀」、码 E002
    assert len(r["失败闭"]) == 1
    闭 = r["失败闭"][0]
    assert 闭["成"] is False
    assert 闭["code"] == "半胀-E002", 闭
    # 库里活半截证 / 活断篱笆各只有一张
    assert len(r["活证"]) == 1
    assert r["活证"][0]["证号"] == 成["证号"]
    assert r["活底令"] == [成["令号"]]

    # 五处对拍：证亮、鼓半写、徽禁、钉板不涂
    五 = 五处对拍(签号)
    assert 五["半截证位亮"] is True
    assert 五["鼓态"] == "半写"
    assert 五["眉徽可回写"] is False
    assert 五["钉板还涂可回写"] is False
    assert 五["有活半截"] is True

    # 对撞留下的活断走同票事务撤令收束，G1 世代仍翻得着
    u = 同票撤令(签号=签号)
    assert u["ok"] is True
    assert u["鼓态"] == "待写" and u["废笔"] == 4
    g1 = [x for x in 导出半截证(签号) if x["半截世代"] == "半胀世代-G1"]
    assert len(g1) == 1
    assert set(g1[0].keys()) == 四列
    assert g1[0]["证号"] == "半证-001"


def test_三线程对撞只一证且邻签开令不碰本签证号(半胀环境):
    半胀环境.挂签钉水(目标页=512)  # 签001 + 钉001
    # 预置客机带两签：给邻签 签002 也钉自己的目标水位
    c2 = 半胀环境.挂签钉水(目标页=256, 签号="签002")
    assert c2[0] == "签002"

    r1 = 双线程对撞开胀("签001", 断笔=4, 线程数=3)
    assert r1["ok"] is True, r1
    assert len(r1["成路"]) == 1
    assert len(r1["失败闭"]) == 2
    assert all(x["code"] == "半胀-E002" for x in r1["失败闭"])
    本签证号 = r1["成路"][0]["证号"]

    # 邻签另开自己的胀令：八笔全墨，转绿
    r2 = 开胀("签002")
    assert r2["ok"] is True and r2["断写"] is False
    assert r2["签号"] == "签002"
    assert r2["令号"] == "令002"          # 令号全局连号：签001 对撞占了 令001
    assert r2["半截世代"] == "半胀世代-G1"  # 世代按签各自计数
    assert r2["停笔"] == 8

    # 邻签导出只认自己的四列，绝不含本签半截证号
    e2 = 导出半截证("签002")
    assert len(e2) == 1
    assert set(e2[0].keys()) == 四列
    assert all(x["签号"] == "签002" for x in e2)
    assert all(x["证号"] != 本签证号 for x in e2)

    五2 = 五处对拍("签002")
    assert 五2["鼓态"] == "成"
    assert 五2["眉徽可回写"] is True
    assert 五2["钉板还涂可回写"] is True

    # 本签仍卡在半截红态，证位亮、徽禁
    五1 = 五处对拍("签001")
    assert 五1["半截证位亮"] is True
    assert 五1["眉徽可回写"] is False
    assert 五1["钉板还涂可回写"] is False
    e1 = 导出半截证("签001")
    assert [x["证号"] for x in e1] == [本签证号]


# ---------------------------------------------------------------------------
# 命名脚本子进程冒烟（联调主链的可执行证据）
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("入口, 中文序号", [("内杀", "一"), ("真杀", "二")])
def test_写杀双入口脚本子进程全绿(tmp_path, 入口, 中文序号):
    数据目录 = tmp_path / f"sk-{入口}"
    p = subprocess.run(
        [sys.executable, str(脚本_写杀), 入口, "--数据目录", str(数据目录)],
        capture_output=True,
        text=True,
        timeout=240,
        env=_子进程环境(数据目录),
    )
    输出 = p.stdout or ""
    错 = p.stderr or ""
    assert p.returncode == 0, f"脚本退出 {p.returncode}：\n{输出[-3000:]}\n{错[-3000:]}"
    assert f"入口{中文序号}结论：全部绿" in 输出, 输出[-3000:]
    # 断写禁回写的红码口径必须出现在脚本输出里
    assert "半胀-E001" in 输出
    assert "令腰半墨" in 输出
    # 收束 → 复胀 → 回写绿的联调后半链
    assert "半胀世代-G1" in 输出 and "半胀世代-G2" in 输出
    assert "4608" in 输出  # 4096 + 512
    if 入口 == "真杀":
        # 真子进程被 SIGKILL 当场杀掉，父进程验到 -9
        assert "returncode=-9" in 输出
        assert "SIGKILL" in 输出 or "SIGKILL 本进程" in 输出


def test_半截证残注脚本子进程灌撕裂景并落注(tmp_path):
    数据目录 = tmp_path / "cz"
    p = subprocess.run(
        [sys.executable, str(脚本_残注), "--数据目录", str(数据目录)],
        capture_output=True,
        text=True,
        timeout=120,
        env=_子进程环境(数据目录),
    )
    输出 = p.stdout or ""
    错 = p.stderr or ""
    assert p.returncode == 0, f"脚本退出 {p.returncode}：\n{输出[-3000:]}\n{错[-3000:]}"
    # 自动灌 half_inf_torn：签001/令001/半证-TORN-G1，墨水停在第 4/8 笔
    assert "half_inf_torn" in 输出
    assert "半证-TORN-G1" in 输出
    assert "墨水停在第4/8笔" in 输出
    assert "半胀-E001" in 输出
    assert "残注完成：1 张证" in 输出
    # 导出只认四列
    assert '"签号"' in 输出 and '"令号"' in 输出
    assert '"半截世代"' in 输出 and '"证号"' in 输出


# ---------------------------------------------------------------------------
# 种子正例 half_inf_ok：八笔全墨、五处齐正、可回写绿
# ---------------------------------------------------------------------------


def test_正例景half_inf_ok五处齐正且回写绿(半胀环境):
    m = 备景(景_OK)
    assert m["景"] == "half_inf_ok"
    assert (m["签号"], m["令号"], m["目标水位"]) == ("签001", "令001", 512)
    assert m["证号"] == "半证-OK-G1" and m["半截世代"] == "半胀世代-G1"
    assert (m["停笔"], m["总笔数"]) == (8, 8) and m["停笔名"] == "成令全墨"

    五 = 五处对拍("签001")
    assert 五["半截证位亮"] is False          # 证已结清，不是活半截
    assert 五["鼓态"] == "成"
    assert 五["孤儿张数"] == 0
    assert 五["眉上可回写徽"] == "亮" and 五["眉徽可回写"] is True
    assert 五["钉板还涂可回写"] is True and 五["可回写真源"] is True
    assert 五["错码"] == [] and 五["五处齐正"] is True

    证 = 导出半截证("签001")
    assert len(证) == 1 and set(证[0].keys()) == 四列
    assert 证[0]["证号"] == "半证-OK-G1"

    w = service.宿侧可分回写("签001")
    assert w.get("ok") is True and not w.get("红")
    assert w.get("空闲页") == 4608            # 4096 + 512
    assert (w.get("囊衡核") or {}).get("通过") is True


# ---------------------------------------------------------------------------
# 两条收束路混走 = 拧花，必须 半胀-E004 失败闭
# ---------------------------------------------------------------------------


def test_缺口笺已落再同票撤令判拧花E004且不回退(半胀环境):
    签号, _ = 半胀环境.挂签钉水(目标页=512)
    r = 开胀(签号, 断笔=4)
    令号, 证号 = r["令号"], r["证号"]
    assert (令号, 证号) == ("令001", "半证-001")

    con = connect()
    # 模拟路径二的「补记」已经落地：缺口账一行 + 笺已标来源缺口补记/态补
    con.execute(
        """INSERT INTO 缺口补记(补号,签号,笺号,原令号,证号,半截世代,页数,态,注,记于)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        ("补001", 签号, "笺900", 令号, 证号, r["半截世代"], 128, "已补", "交错补记", "t"),
    )
    con.execute(
        "INSERT INTO 归还笺廊(笺号,令号,签号,页数,态,来源) VALUES (?,?,?,?,?,?)",
        ("笺900", 令号, 签号, 128, "补", "缺口补记"),
    )
    con.commit()
    con.close()

    with pytest.raises(半胀错) as ei:
        同票撤令(签号=签号)
    assert ei.value.code == "半胀-E004"
    assert "拧花" in ei.value.msg or "拧花" in str(ei.value)

    # 拧花即错：原残态一字不回退（鼓仍半写、底仍开断、证仍半截）
    con = connect()
    鼓 = rows(con, "SELECT 态 FROM 胀缩鼓 WHERE 令号=?", (令号,))[0]
    底 = rows(con, "SELECT 态 FROM 半胀令底 WHERE 令号=?", (令号,))[0]
    证行 = rows(con, "SELECT 态 FROM 半胀证 WHERE 证号=?", (证号,))[0]
    簿 = rows(con, "SELECT 计数 FROM 半胀错码 WHERE 码='半胀-E004'")
    con.close()
    assert 鼓["态"] == "半写" and 底["态"] == "开断" and 证行["态"] == "半截"
    assert 簿 and 簿[0]["计数"] >= 1


def test_先同票撤令后缺口笺指向撤令再清判拧花E004(半胀环境):
    签号, _ = 半胀环境.挂签钉水(目标页=512)
    r = 开胀(签号, 断笔=4)
    令号 = r["令号"]

    u = 同票撤令(签号=签号)
    assert u["鼓态"] == "待写" and u["废笔"] == 4

    # 交错顺序：撤令之后，缺口笺才落进廊并指向这张已撤的令
    con = connect()
    con.execute(
        "INSERT INTO 归还笺廊(笺号,令号,签号,页数,态,来源) VALUES (?,?,?,?,?,?)",
        ("笺901", 令号, 签号, 128, "入", "胀"),
    )
    con.commit()
    con.close()

    with pytest.raises(半胀错) as ei:
        缺口补记再清(签号=签号)
    assert ei.value.code == "半胀-E004"

    # 缺口账不得落字、笺仍在廊（失败闭，不产生半吊子补记）
    con = connect()
    补 = rows(con, "SELECT COUNT(*) AS n FROM 缺口补记 WHERE 笺号='笺901'")
    笺 = rows(con, "SELECT 态 FROM 归还笺廊 WHERE 笺号='笺901'")[0]
    con.close()
    assert 补[0]["n"] == 0 and 笺["态"] == "入"
