#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""半截证残注 · scripts/半截证残注.py

把核上翻得出的半截证逐张做「残注」：记下签号、令号、半截世代、证号
（导出只认这四列），以及墨水停在第几笔、鼓态、孤儿张数、眉徽与钉板
口径，回写进 ``半胀证.残注``，并打印残注册。

用法：
    python scripts/半截证残注.py                 # 无证据时自动灌 half_inf_torn 再注
    python scripts/半截证残注.py 注 --签号 签001
    python scripts/半截证残注.py 导出 --签号 签001
    python scripts/半截证残注.py --数据目录 /tmp/xxx --灌景 half_inf_torn
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
WORKSPACE = BACKEND.parent
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("预置目录", str(WORKSPACE / "fixtures"))

from app.db import connect, rows  # noqa: E402
from app.modules.胀令半截回滚 import (  # noqa: E402
    备景,
    五处对拍,
    导出半截证,
    错码簿,
    景_TORN,
)
from app.modules.胀令半截回滚._ledger import 确保半胀表, 现在  # noqa: E402

四列 = ["签号", "令号", "半截世代", "证号"]


def 取证据(con, 签号: str | None):
    sql = "SELECT * FROM 半胀证"
    args: tuple = ()
    if 签号:
        sql += " WHERE 签号=?"
        args = (签号,)
    sql += " ORDER BY rowid"
    return rows(con, sql, args)


def 残注一张(con, cert: dict) -> dict:
    签号 = cert["签号"]
    五 = 五处对拍(签号, con)
    鼓 = 五.get("鼓上令") or {}
    状态码 = "、".join(五.get("错码") or []) or "无错码"
    注文 = (
        f"残注@{现在()}：墨水停在第{cert['停笔']}/{cert['总笔数']}笔"
        f"（{cert.get('停笔名') or '未记名'}）；"
        f"鼓上令 {cert['令号']} 态={鼓.get('态')}；"
        f"廊孤儿 {五['孤儿张数']} 张；"
        f"眉徽={'亮' if 五['眉徽可回写'] else '禁'}，"
        f"钉板涂可回写={'是' if 五['钉板还涂可回写'] else '否'}；"
        f"口径={状态码}；证态={cert['态']}"
    )
    旧注 = cert.get("残注") or ""
    新注 = 注文 if not 旧注 else f"{旧注} || {注文}"
    con.execute("UPDATE 半胀证 SET 残注=?, 更新于=? WHERE 证号=?", (新注, 现在(), cert["证号"]))
    con.commit()
    return {"注文": 注文, "五处": 五}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="半截证残注")
    ap.add_argument("动作", nargs="?", default="注", choices=["注", "导出"])
    ap.add_argument("--签号", default=None)
    ap.add_argument("--数据目录", default=os.environ.get("数据目录") or str(BACKEND / "data-半胀演"))
    ap.add_argument("--灌景", default=None, choices=["half_inf_ok", "half_inf_torn"])
    ap.add_argument("--不灌景", action="store_true", help="库里没证也不自动灌撕裂景")
    args = ap.parse_args(argv)

    os.environ["数据目录"] = args.数据目录
    Path(args.数据目录).mkdir(parents=True, exist_ok=True)

    from app.seed import 初始化库
    初始化库()

    con = connect()
    确保半胀表(con)

    certs = 取证据(con, args.签号)
    if not certs and not args.不灌景:
        景 = args.灌景 or 景_TORN
        m = 备景(景, con)
        con.commit()
        print(f"[灌景] {景}：签号={m['签号']} 令号={m['令号']} 目标水位={m['目标水位']} "
              f"墨水停在第{m['停笔']}/{m['总笔数']}笔（{m['停笔名']}）")
        certs = 取证据(con, args.签号)
    elif args.灌景:
        m = 备景(args.灌景, con)
        con.commit()
        print(f"[灌景] {args.灌景}：签号={m['签号']} 令号={m['令号']} "
              f"目标水位={m['目标水位']} 停笔={m['停笔']}")
        certs = 取证据(con, args.签号)

    if args.动作 == "导出":
        print(json.dumps(导出半截证(args.签号, con), ensure_ascii=False, indent=2))
        con.close()
        return 0

    print("=" * 72)
    print("半截证残注册 · 导出列只认：" + "、".join(四列))
    print("=" * 72)
    if not certs:
        print("（核上没有半截证）眉上可回写徽禁亮，钉板不许再涂可回写。")
        con.close()
        return 0

    红 = 0
    for c in certs:
        果 = 残注一张(con, c)
        row = {k: c[k] for k in 四列}
        print(f"\n● 证号={row['证号']}")
        print(f"  签号={row['签号']}  令号={row['令号']}  半截世代={row['半截世代']}")
        print(f"  证态={c['态']}  停笔={c['停笔']}/{c['总笔数']}")
        print(f"  残注：{果['注文']}")
        码 = 果["五处"].get("错码") or []
        if any(x in ("半胀-E003", "半胀-E004") for x in 码):
            红 += 1
            print(f"  判定：红（{ '、'.join(码) } 整笔错/拧花）")
        elif c["态"] == "半截":
            print(f"  判定：残（半截未收束，回写闸闭，错码 {'、'.join(码) or '半胀-E001'}）")
        else:
            print(f"  判定：已收束（{c['态']}），世代留痕可导出；口径 {'、'.join(码) or '齐正'}")

    print("\n" + "-" * 72)
    print("导出四列 JSON：")
    print(json.dumps(导出半截证(args.签号, con), ensure_ascii=False, indent=2))
    簿 = {x["码"]: x["名"] for x in 错码簿(con)}
    print("错码簿：" + "；".join(f"{k}={v}" for k, v in sorted(簿.items())))
    con.close()
    print(f"\n残注完成：{len(certs)} 张证，其中红 {红} 张。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
