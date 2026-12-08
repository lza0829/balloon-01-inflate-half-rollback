#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""胀令写杀双入口 · scripts/胀令写杀双入口.py

两个入口都把胀令写到「令腰」（墨水第 4 / 8 笔）再当场杀掉：

1. 内杀（进程内写杀）：开胀门在腰笔提交后触发杀断钩子（模拟当场杀进程），
   进程不死，随即翻半截证、五处对拍、验证断写禁回写，再同票撤令、复胀看绿。
2. 真杀（真子进程写杀）：spawn 本脚本 ``--worker`` 子进程，worker 在腰笔
   落墨提交后对自己 ``SIGKILL``；父进程验 ``returncode == -9``，再翻证、
   清残、复胀、回写，一路看绿。

用法：
    python scripts/胀令写杀双入口.py                # 两个入口都跑（临时数据目录）
    python scripts/胀令写杀双入口.py 内杀 --数据目录 /tmp/d1
    python scripts/胀令写杀双入口.py 真杀 --数据目录 /tmp/d2
    python scripts/胀令写杀双入口.py --worker --数据目录 /tmp/d2   # 内部 worker
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
WORKSPACE = BACKEND.parent
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("预置目录", str(WORKSPACE / "fixtures"))


class 半胀杀断(Exception):
    """进程内模拟「墨水停在令腰，当场杀掉进程」的断点。"""


class 校验台:
    def __init__(self, 名: str):
        self.名 = 名
        self.项: list[bool] = []

    def 查(self, 名: str, 条件: bool, 详情: str = "") -> bool:
        self.项.append(bool(条件))
        标记 = "绿✓" if 条件 else "红✗"
        print(f"  [{标记}] {名}" + (f" — {详情}" if 详情 else ""))
        return bool(条件)

    @property
    def ok(self) -> bool:
        return all(self.项)


def 设环境(数据目录: str | Path) -> Path:
    d = Path(数据目录)
    d.mkdir(parents=True, exist_ok=True)
    os.environ["数据目录"] = str(d)
    return d


def 备链() -> str:
    """挂宿页仓 → 挂客机囊签（预置两签）→ 给签001 钉 512 目标水位。"""
    from app.seed import 初始化库

    初始化库()
    from app import service

    a = service.灌入宿页()
    assert a.get("ok"), a
    b = service.挂客机囊签()
    assert b.get("ok"), b
    c = service.钉目标水位("签001", 512)
    assert c.get("ok"), c
    return c["签号"]


def 翻证与对拍(签号: str) -> tuple[list[dict], dict]:
    from app.modules.胀令半截回滚 import 导出半截证, 五处对拍

    return 导出半截证(签号), 五处对拍(签号)


def 收束复胀看绿(台: 校验台, 签号: str, 期望令号: str = "令002") -> None:
    """撤令清残 → 再胀满笔 → 强回写绿 → 五处亮。"""
    from app.modules.胀令半截回滚 import 同票撤令, 开胀, 半胀强回写

    u = 同票撤令(签号=签号)
    台.查("同票事务撤令：鼓态退回待写、四笔墨痕作废",
          u.get("鼓态") == "待写" and u.get("废笔") == 4,
          f"鼓态={u.get('鼓态')} 废笔={u.get('废笔')}")

    证, _ = 翻证与对拍(签号)
    台.查("清残交错后半截世代仍翻得着（G1 留痕）",
          len(证) >= 1 and any(x["半截世代"] == "半胀世代-G1" for x in 证),
          str(证))

    r = 开胀(签号)
    台.查("残清干净再胀：八笔全墨期望绿",
          r.get("ok") is True and r.get("断写") is False
          and r.get("令号") == 期望令号 and r.get("半截世代") == "半胀世代-G2",
          f"令号={r.get('令号')} 世代={r.get('半截世代')} 停笔={r.get('停笔')}")

    w = 半胀强回写(签号)
    台.查("再胀后宿侧可分回写成功（4096+512=4608）",
          w.get("ok") is True and w.get("空闲页") == 4608,
          str({k: w.get(k) for k in ("ok", "空闲页", "err", "code")}))

    _, 五 = 翻证与对拍(签号)
    台.查("绿后眉上可回写徽亮、钉板涂可回写",
          五["眉徽可回写"] is True and 五["钉板还涂可回写"] is True
          and 五["鼓态"] == "成" and 五["孤儿张数"] == 0,
          f"徽={五['眉上可回写徽']} 钉板={五['钉板还涂可回写']} 鼓={五['鼓态']}")


def 入口_进程内(数据目录: str | Path) -> dict:
    d = 设环境(数据目录)
    print(f"\n===== 入口一 · 进程内写杀（数据目录 {d}）=====")
    签号 = 备链()
    台 = 校验台("内杀")

    from app.modules.胀令半截回滚 import 开胀, 半胀强回写, 半胀错, 令腰笔序

    def 杀钩(ctx: dict) -> None:
        print(f"  [杀] 腰笔「{ctx['停笔名']}」提交后当场杀断："
              f"签={ctx['签号']} 令={ctx['令号']} 证={ctx['证号']} "
              f"世代={ctx['半截世代']} 停笔={ctx['停笔']}/{ctx['总笔数']}")
        raise 半胀杀断("墨水停在令腰，当场杀掉进程（进程内模拟）")

    killed = False
    try:
        开胀(签号, 断笔=令腰笔序, 杀钩=杀钩)
    except 半胀杀断:
        killed = True
    台.查("杀断点落在令腰第4笔且钩子触发", killed)

    证, 五 = 翻证与对拍(签号)
    台.查("半截证翻得着，导出只认 签号/令号/半截世代/证号",
          len(证) == 1 and set(证[0].keys()) == {"签号", "令号", "半截世代", "证号"},
          str(证))
    台.查("五处①核：半截证位亮", 五["半截证位亮"] is True)
    台.查("五处②鼓：那截半写落标 半写", 五["鼓态"] == "半写", f"鼓态={五['鼓态']}")
    台.查("五处③廊：进程内断写无孤儿笺", 五["孤儿张数"] == 0)
    台.查("五处④眉：可回写徽禁亮（不乱跳）", 五["眉徽可回写"] is False)
    台.查("五处⑤钉板：不再涂可回写", 五["钉板还涂可回写"] is False)

    红码 = ""
    try:
        半胀强回写(签号)
    except 半胀错 as e:
        红码 = e.code
        print(f"  [红] 断写禁回写，强写被闸：{e.code} {e.msg}")
    台.查("断写禁回写：强写红且错码前缀「半胀」",
          bool(红码.startswith("半胀")) and 红码 == "半胀-E001", 红码)

    收束复胀看绿(台, 签号)
    print(f"  → 入口一结论：{'全部绿' if 台.ok else '有红项'}")
    return {"ok": 台.ok, "入口": "进程内", "校验": [x for x in 台.项]}


def 工人模式(数据目录: str) -> int:
    """真子进程 worker：备链 → 写到令腰 → 对自己 SIGKILL。"""
    d = 设环境(数据目录)
    print(f"[worker] pid={os.getpid()} 数据目录={d}", flush=True)
    签号 = 备链()
    from app.modules.胀令半截回滚 import 开胀, 令腰笔序

    def 真杀钩(ctx: dict) -> None:
        print(f"[worker] 腰笔已 durable：{ctx['令号']} {ctx['证号']} "
              f"停笔={ctx['停笔']}；现在 SIGKILL 本进程", flush=True)
        os.kill(os.getpid(), signal.SIGKILL)
        os._exit(137)  # 兜底（正常到不了）

    开胀(签号, 断笔=令腰笔序, 杀钩=真杀钩)
    print("[worker] 异常：杀钩未杀掉进程", flush=True)
    os._exit(0)


def 入口_真子进程(数据目录: str | Path) -> dict:
    d = 设环境(数据目录)
    print(f"\n===== 入口二 · 真子进程写杀（数据目录 {d}）=====")
    cmd = [sys.executable, str(Path(__file__).resolve()),
           "--worker", "--数据目录", str(d)]
    env = dict(os.environ)
    env["数据目录"] = str(d)
    env["预置目录"] = str(WORKSPACE / "fixtures")
    print(f"  [spawn] {' '.join(cmd)}")
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env)
    tail = (p.stdout or "").strip().splitlines()[-4:]
    for line in tail:
        print(f"  worker│ {line}")
    if p.stderr and p.stderr.strip():
        print("  worker stderr 尾部：")
        for line in p.stderr.strip().splitlines()[-6:]:
            print(f"  worker! {line}")

    台 = 校验台("真杀")
    台.查("子进程被 SIGKILL 当场杀掉（returncode=-9）", p.returncode == -9,
          f"returncode={p.returncode}")

    签号 = "签001"
    证, 五 = 翻证与对拍(签号)
    台.查("被杀后半截证仍翻得着（开胀与半截证同成败、腰笔已提交）",
          len(证) == 1 and 证[0]["半截世代"] == "半胀世代-G1"
          and set(证[0]) == {"签号", "令号", "半截世代", "证号"}, str(证))

    from app.db import connect, rows
    from app.modules.胀令半截回滚._ledger import 确保半胀表
    证号 = 证[0]["证号"] if 证 else "半证-001"
    con = connect()
    确保半胀表(con)
    c = rows(con, "SELECT 停笔,总笔数,态,停笔名 FROM 半胀证 WHERE 证号=?", (证号,))
    con.close()
    台.查("证上记下墨水停在第4/8笔（令腰）",
          bool(c) and c[0]["停笔"] == 4 and c[0]["总笔数"] == 8 and c[0]["态"] == "半截",
          f"证号={证号} " + str([dict(x) for x in c]))

    台.查("五处②鼓：父进程翻到半写残", 五["鼓态"] == "半写", f"鼓态={五['鼓态']}")
    台.查("五处④眉：徽禁", 五["眉徽可回写"] is False)
    台.查("五处⑤钉板：不涂", 五["钉板还涂可回写"] is False)

    # 断写禁回写：父进程就在被杀后的残态上强写，必须红在 半胀-E001
    from app.modules.胀令半截回滚 import 半胀强回写, 半胀错

    红码 = ""
    try:
        半胀强回写(签号)
    except 半胀错 as e:
        红码 = e.code
        print(f"  [红] 真杀残态强写被闸：{e.code} {e.msg}")
    台.查("断写禁回写：真杀后残态强写红且码为 半胀-E001",
          红码 == "半胀-E001", 红码)

    收束复胀看绿(台, 签号)
    print(f"  → 入口二结论：{'全部绿' if 台.ok else '有红项'}")
    return {"ok": 台.ok, "入口": "真子进程", "returncode": p.returncode,
            "校验": [x for x in 台.项]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="胀令写杀双入口")
    ap.add_argument("入口", nargs="?", default="双入口",
                    choices=["双入口", "内杀", "真杀"])
    ap.add_argument("--worker", action="store_true", help="内部：SIGKILL worker 模式")
    ap.add_argument("--数据目录", default=None)
    args = ap.parse_args(argv)

    if args.worker:
        return 工人模式(args.数据目录 or tempfile.mkdtemp(prefix="半胀工-"))

    if args.入口 == "内杀":
        d = args.数据目录 or tempfile.mkdtemp(prefix="半胀内杀-")
        r = 入口_进程内(d)
        return 0 if r["ok"] else 1
    if args.入口 == "真杀":
        d = args.数据目录 or tempfile.mkdtemp(prefix="半胀真杀-")
        r = 入口_真子进程(d)
        return 0 if r["ok"] else 1

    d1 = tempfile.mkdtemp(prefix="半胀内杀-")
    d2 = tempfile.mkdtemp(prefix="半胀真杀-")
    r1 = 入口_进程内(d1)
    r2 = 入口_真子进程(d2)
    print("\n" + "#" * 72)
    print(f"双入口总判：内杀={'绿' if r1['ok'] else '红'}，"
          f"真子进程杀={'绿' if r2['ok'] else '红'}")
    print("#" * 72)
    return 0 if (r1["ok"] and r2["ok"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
