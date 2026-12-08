# -*- coding: utf-8 -*-
"""胀令半截回滚 · 半胀袋。

胀令路由接上四只空桩：

- :mod:`half_inflate_gate`  开胀门（八笔墨水 / 令腰断写 / 真双线程失败闭）
- :mod:`cmd_tx_unwind`     同票事务撤令
- :mod:`gap_slip_clear`    缺口笺补记再清
- :mod:`orphan_slip_scan`  按签号倒出孤儿笺

对外只暴露四列导出：签号、令号、半截世代、证号。
错码前缀一律「半胀」，主错码 ``半胀-E001 半截胀未回滚``。
"""
from __future__ import annotations

from . import _ledger as 核
from ._ledger import (
    半胀错,
    半胀强回写,
    备景,
    归空半截证,
    抽走半截证,
    导出半截证,
    导出半截证JSON,
    五处对拍,
    安全五处,
    错码簿,
    守卫可回写,
    确保半胀表,
    检测拧花,
    码_半截未回滚,
    码_双令争签,
    码_证空令成,
    码_拧花,
    总笔数,
    令腰笔序,
    墨笔名,
    景_OK,
    景_TORN,
    景名录,
    导出列,
)
from .half_inflate_gate import 开胀, 双线程对撞开胀
from .cmd_tx_unwind import 同票撤令
from .gap_slip_clear import 缺口补记再清, 清半写残
from .orphan_slip_scan import 扫孤儿, 倒出孤儿

__all__ = [
    "核",
    "半胀错",
    "半胀强回写",
    "备景",
    "归空半截证",
    "抽走半截证",
    "导出半截证",
    "导出半截证JSON",
    "五处对拍",
    "安全五处",
    "错码簿",
    "守卫可回写",
    "确保半胀表",
    "检测拧花",
    "开胀",
    "双线程对撞开胀",
    "同票撤令",
    "缺口补记再清",
    "清半写残",
    "扫孤儿",
    "倒出孤儿",
    "码_半截未回滚",
    "码_双令争签",
    "码_证空令成",
    "码_拧花",
    "总笔数",
    "令腰笔序",
    "墨笔名",
    "景_OK",
    "景_TORN",
    "景名录",
    "导出列",
]
