# -*- coding: utf-8 -*-
"""半胀袋 HTTP 路由：把胀令路由接到四只空桩上。

所有业务失败沿用本仓风格：HTTP 200 + ``{ok:false, code, err}``；
半胀错码一律以「半胀」开头。
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from . import (
    半胀错,
    半胀强回写,
    备景,
    归空半截证,
    抽走半截证,
    导出半截证,
    五处对拍,
    错码簿,
    开胀,
    双线程对撞开胀,
    同票撤令,
    缺口补记再清,
    扫孤儿,
    倒出孤儿,
)

router = APIRouter(prefix="/api/半胀", tags=["半胀半截回滚"])


class 景体(BaseModel):
    景: str = "half_inf_torn"


class 签号体(BaseModel):
    签号: str | None = None


class 开胀体(BaseModel):
    签号: str
    目标页: int | None = None
    断笔: int | str | None = None
    双线程: bool = False


class 撤令体(BaseModel):
    签号: str | None = None
    令号: str | None = None
    证号: str | None = None
    半截世代: str | None = None
    原因: str = ""


class 缺口体(BaseModel):
    签号: str | None = None
    笺号: str | None = None
    注: str = ""


class 证号体(BaseModel):
    证号: str


def _红(e: 半胀错) -> dict:
    return {"ok": False, "红": True, "code": e.code, "错码": e.code, "err": e.msg,
            "msg": e.msg, "payload": e.payload}


@router.get("/健康")
def 半胀健康():
    return {"ok": True, "袋": "胀令半截回滚", "四桩": [
        "half_inflate_gate.py", "cmd_tx_unwind.py",
        "gap_slip_clear.py", "orphan_slip_scan.py"]}


@router.post("/灌景")
def 灌景(body: 景体):
    try:
        return 备景(body.景)
    except ValueError as e:
        return {"ok": False, "err": str(e)}


@router.get("/五处")
def 五处(签号: str | None = None):
    return 五处对拍(签号)


@router.get("/导出半截证")
def 导出(签号: str | None = None):
    return {"ok": True, "列": ["签号", "令号", "半截世代", "证号"],
            "导出": 导出半截证(签号)}


@router.get("/孤儿")
def 孤儿(签号: str | None = None):
    return 倒出孤儿(签号)


@router.post("/开胀")
def 开胀路由(body: 开胀体):
    try:
        if body.双线程:
            return 双线程对撞开胀(body.签号, 断笔=body.断笔 or 4)
        return 开胀(body.签号, 目标页=body.目标页, 断笔=body.断笔)
    except 半胀错 as e:
        return _红(e)


@router.post("/同票撤令")
def 同票撤令路由(body: 撤令体):
    try:
        return 同票撤令(签号=body.签号, 令号=body.令号, 证号=body.证号,
                        半截世代=body.半截世代, 原因=body.原因)
    except 半胀错 as e:
        return _红(e)


@router.post("/缺口补清")
def 缺口补清路由(body: 缺口体):
    try:
        return 缺口补记再清(签号=body.签号, 笺号=body.笺号, 注=body.注)
    except 半胀错 as e:
        return _红(e)


@router.post("/强回写")
def 强回写路由(body: 签号体):
    try:
        return 半胀强回写(签号=body.签号)
    except 半胀错 as e:
        return _红(e)


@router.post("/归空证")
def 归空证路由(body: 证号体):
    return 归空半截证(body.证号)


@router.post("/抽走证")
def 抽走证路由(body: 证号体):
    return 抽走半截证(body.证号)


@router.get("/错码簿")
def 错码簿路由():
    return {"ok": True, "错码": 错码簿()}
