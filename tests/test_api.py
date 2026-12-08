"""Модульные тесты API редактора диаграмм (ЛР №4). Запуск: pytest tests/ -q"""
import httpx
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_create_diagram():
    r = client.post("/diagrams", json={"name": "Обработка заявки"})
    assert r.status_code == 201
    assert r.json()["id"] > 0


def test_duplicate_name_conflict():
    client.post("/diagrams", json={"name": "Дубль"})
    r = client.post("/diagrams", json={"name": "Дубль"})
    assert r.status_code == 409


def test_get_diagram_not_found():
    assert client.get("/diagrams/9999").status_code == 404


def _mk(name="Схема тест"):
    r = client.post("/diagrams", json={"name": name})
    return r.json()["id"]


def test_add_block_and_connection():
    did = _mk("Блоки")
    a = client.post(f"/diagrams/{did}/blocks", json={"key": "start", "kind": "start"})
    b = client.post(f"/diagrams/{did}/blocks", json={"key": "task", "kind": "action"})
    assert a.status_code == b.status_code == 201
    r = client.post(f"/diagrams/{did}/connections", json={"source": "start", "target": "task"})
    assert r.status_code == 201


def test_duplicate_block_key_conflict():
    did = _mk("Ключ")
    client.post(f"/diagrams/{did}/blocks", json={"key": "start", "kind": "start"})
    r = client.post(f"/diagrams/{did}/blocks", json={"key": "start", "kind": "action"})
    assert r.status_code == 409


def test_invalid_kind_rejected():
    did = _mk("Тип")
    r = client.post(f"/diagrams/{did}/blocks", json={"key": "x", "kind": "unknown"})
    assert r.status_code == 422


def test_validate_reports_dead_end():
    did = _mk("Тупик")
    client.post(f"/diagrams/{did}/blocks", json={"key": "start", "kind": "start"})
    r = client.post(f"/diagrams/{did}/validate")
    assert r.status_code == 200
    codes = [i["code"] for i in r.json()["issues"]]
    assert "DEAD_END" in codes


def test_export_bpmn_content_type():
    did = _mk("Экспорт")
    client.post(f"/diagrams/{did}/blocks", json={"key": "start", "kind": "start"})
    r = client.post(f"/diagrams/{did}/export/bpmn")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert b"bpmn:definitions" in r.content


def test_metrics_endpoint():
    client.get("/health")
    body = client.get("/metrics").text
    assert "http_requests_total" in body


def test_predict_export():
    did = _mk("Прогноз")
    client.post(f"/diagrams/{did}/blocks", json={"key": "start", "kind": "start"})
    r = client.post("/predict/export", json={"diagram_id": did})
    assert r.status_code == 200
    assert "predicted_export_seconds" in r.json()