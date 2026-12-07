from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
os.environ["数据目录"] = str(ROOT / "data-smoke")
os.environ["预置目录"] = str(ROOT / "fixtures")

from app.main import app  # noqa: E402
from app.seed import 初始化库  # noqa: E402


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    d = tmp_path / "data"
    monkeypatch.setenv("数据目录", str(d))
    monkeypatch.setenv("预置目录", str(ROOT / "fixtures"))
    初始化库()
    yield


def test_健康():
    c = TestClient(app)
    r = c.get("/api/健康")
    assert r.status_code == 200
    assert r.json()["名"] == "气囊"


def test_空桩数量():
    c = TestClient(app)
    r = c.get("/api/总览")
    assert len(r.json()["空桩"]) >= 22


def test_零一主链囊衡核():
    c = TestClient(app)
    r = c.post("/api/零一主链")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["囊衡核"]["通过"] is True
    assert body["囊衡核"]["水位已钉"] and body["囊衡核"]["胀令已成"]
    assert body["囊衡核"]["归还已入"] and body["囊衡核"]["可分已回写"]
