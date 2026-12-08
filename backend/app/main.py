from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import seed
from app.routers import api
from app.modules.胀令半截回滚.routes import router as 半胀路由

app = FastAPI(title="气囊", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def _启动():
    seed.初始化库()


app.include_router(api)
# 胀令半截回滚袋：half_inflate_gate / cmd_tx_unwind / gap_slip_clear / orphan_slip_scan
app.include_router(半胀路由)
