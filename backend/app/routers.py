from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app import service

api = APIRouter(prefix="/api")


class 水位体(BaseModel):
    签号: str | None = None
    目标页: int = 512


class 签号体(BaseModel):
    签号: str | None = None


@api.get("/健康")
def 健康():
    return {"ok": True, "名": "气囊"}


@api.get("/总览")
def 总览():
    return service.总览()


@api.get("/囊衡核")
def 囊衡核():
    return service.囊衡核()


@api.post("/囊面卸净")
def 囊面卸净():
    return service.囊面卸净()


@api.post("/灌入宿页")
def 灌入宿页():
    return service.灌入宿页()


@api.post("/挂客机囊签")
def 挂客机囊签():
    return service.挂客机囊签()


@api.post("/钉目标水位")
def 钉目标水位(body: 水位体 = 水位体()):
    return service.钉目标水位(body.签号, body.目标页)


@api.post("/下发胀令")
def 下发胀令(body: 签号体 = 签号体()):
    return service.下发胀令(body.签号)


@api.post("/宿侧可分回写")
def 宿侧可分回写(body: 签号体 = 签号体()):
    return service.宿侧可分回写(body.签号)


@api.post("/零一主链")
def 零一主链():
    return service.零一主链()
