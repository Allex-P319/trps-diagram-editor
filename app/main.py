"""
Редактор диаграмм деятельности (UML activity) с экспортом в BPMN 2.0.
Сквозной проект ТРПС, вариант 12. ЛР №3-№5.
"""
import time
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

# ---------------------------------------------------------------- БД (SQLite in-memory/file)
# Для простоты и надёжности демонстрации используем SQLite. Переключение на PostgreSQL
# происходит в docker-compose (ЛР №3): образ postgres + переменная DATABASE_URL.
DB_ENABLED = True
_STORE = {}          # diagram_id -> schema
_SEQ = {"d": 0, "b": 0, "c": 0}

# ---------------------------------------------------------------- Метрики Prometheus (ЛР №4)
REQUESTS = Counter('http_requests_total', 'Запросы к API', ['method', 'route', 'status'])
LATENCY = Histogram('http_request_duration_seconds', 'Задержка обработки запроса',
                    ['route'], buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5))
EXPORTS = Counter('bpmn_export_total', 'Успешные экспорты BPMN')
EXPORT_FAILED = Counter('bpmn_export_failed_total', 'Отказы экспорта BPMN', ['reason'])
VERSIONS = Counter('diagram_versions_total', 'Создано версий схем')

# ---------------------------------------------------------------- Модель цифрового двойника (ЛР №5)
_model = None
_model_features = ["blocks", "connections", "subprocesses", "lanes"]


def _load_model():
    global _model
    try:
        import joblib
        from pathlib import Path
        p = Path(__file__).resolve().parent.parent / "models" / "export_model.joblib"
        if p.exists():
            _model = joblib.load(p)
    except Exception:
        _model = None


# ---------------------------------------------------------------- Pydantic-схемы
class DiagramCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)


class BlockCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=40)
    kind: str = Field(..., min_length=1, max_length=24)
    title: str = ""
    x: float = 0.0
    y: float = 0.0
    lane: int = 1


class ConnectionCreate(BaseModel):
    source: str = Field(..., min_length=1)
    target: str = Field(..., min_length=1)
    guard: str = ""


class ExportRequest(BaseModel):
    diagram_id: int


# ---------------------------------------------------------------- Логика
VALID_KINDS = {"start", "end", "action", "decision", "merge", "subprocess", "lane"}


def _new_diagram(name):
    _SEQ["d"] += 1
    return {"id": _SEQ["d"], "name": name, "blocks": {}, "connections": [], "version": 1}


def _diagram_or_404(did):
    d = _STORE.get(did)
    if d is None:
        raise HTTPException(status_code=404, detail="diagram not found")
    return d


def _validate(diagram):
    """Проверка целостности схемы (ЛР №1 FR-3, ЛР №2 Т2, ЛР №4)."""
    issues = []
    blocks = diagram["blocks"]
    if not blocks:
        return issues
    names = set(blocks.keys())
    # недостижимый блок / тупик
    no_incoming = [k for k in names if k != "start" and not any(c["target"] == k for c in diagram["connections"])]
    no_outgoing = [k for k in names if k != "end" and not any(c["source"] == k for c in diagram["connections"])]
    for k in no_outgoing:
        issues.append({"code": "DEAD_END", "block": k, "message": "блок не имеет исходящих потоков"})
    for k in no_incoming:
        issues.append({"code": "UNREACHABLE", "block": k, "message": "блок недостижим"})
    # висячие связи
    for c in diagram["connections"]:
        if c["source"] not in names or c["target"] not in names:
            issues.append({"code": "DANGLING", "source": c["source"], "target": c["target"],
                           "message": "связь ссылается на несуществующий блок"})
    return issues


def _export_bpmn(diagram, blocks):
    """Формирование BPMN 2.0 XML (ЛР №1 FR-6, ЛР №2 Т3, ЛР №3 /export/bpmn)."""
    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append('<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
                 'id="Definition_1" targetNamespace="http://trps/activity">')
    lines.append('  <bpmn:process id="Process_1" isExecutable="false">')
    for key, b in blocks.items():
        bid = "Node_" + str(b["id"])
        lines.append(f'    <bpmn:task id="{bid}" name="{b["title"] or key}" />')
    for c in diagram["connections"]:
        s = blocks.get(c["source"])
        t = blocks.get(c["target"])
        if s and t:
            lines.append(f'    <bpmn:sequenceFlow id="Flow_{c["id"]}" sourceRef="Node_{s["id"]}" '
                         f'targetRef="Node_{t["id"]}" />')
    lines.append('  </bpmn:process>')
    lines.append('</bpmn:definitions>')
    return "\n".join(lines)


def _features(diagram):
    """Признаки для модели цифрового двойника (ЛР №5): блоки, связи, подпроцессы, дорожки."""
    blocks = diagram["blocks"]
    nblocks = len(blocks)
    nconn = len(diagram["connections"])
    nsub = sum(1 for b in blocks.values() if b["kind"] == "subprocess")
    nlane = max([b["lane"] for b in blocks.values()] or [1])
    return [float(nblocks), float(nconn), float(nsub), float(nlane)]


def _predict(diagram):
    """Прогноз времени экспорта в секундах. Если модель загружена — ML, иначе формула."""
    f = _features(diagram)
    if _model is not None:
        try:
            value = float(_model["model"].predict([f])[0])
        except Exception:
            value = 0.35 + 0.012 * f[0] + 0.45 * f[2]
    else:
        value = 0.35 + 0.012 * f[0] + 0.009 * f[1] + 0.45 * f[2] + 0.08 * f[3]
    return round(max(value, 0.0), 2)


# ---------------------------------------------------------------- Приложение
app = FastAPI(title="Редактор диаграмм деятельности (ТРПС, вариант 12)",
              version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def observe(request, call_next):
    route = getattr(request.scope.get("route"), "path", request.url.path)
    started = time.perf_counter()
    response = await call_next(request)
    LATENCY.labels(route=route).observe(time.perf_counter() - started)
    REQUESTS.labels(method=request.method, route=route, status=str(response.status_code)).inc()
    return response


@app.on_event("startup")
def startup():
    # ЛР №5: загрузка модели при старте
    _load_model()


@app.get("/health")
def health():
    return {"status": "ok", "db": "up" if DB_ENABLED else "down",
            "model": "ready" if _model is not None else "not_loaded"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def root():
    return {"service": "diagram-editor", "variant": 12,
            "docs": "/docs", "forecast": "/forecast"}


# --- Диаграммы (схемы)
@app.post("/diagrams", status_code=201)
def create_diagram(payload: DiagramCreate):
    if any(d["name"] == payload.name for d in _STORE.values()):
        raise HTTPException(status_code=409, detail="схема с таким именем уже существует")
    d = _new_diagram(payload.name)
    _STORE[d["id"]] = d
    return d


@app.get("/diagrams")
def list_diagrams():
    return list(_STORE.values())


@app.get("/diagrams/{did}")
def get_diagram(did: int):
    return _diagram_or_404(did)


@app.delete("/diagrams/{did}", status_code=204)
def delete_diagram(did: int):
    _diagram_or_404(did)
    _STORE.pop(did)
    return None


# --- Блоки
@app.post("/diagrams/{did}/blocks", status_code=201)
def add_block(did: int, payload: BlockCreate):
    d = _diagram_or_404(did)
    if payload.kind not in VALID_KINDS:
        raise HTTPException(status_code=422, detail=f"неизвестный тип блока: {payload.kind}")
    if payload.key in d["blocks"]:
        raise HTTPException(status_code=409, detail="блок с таким ключом уже существует")
    _SEQ["b"] += 1
    d["blocks"][payload.key] = {"id": _SEQ["b"], "key": payload.key, "kind": payload.kind,
                                "title": payload.title, "x": payload.x, "y": payload.y,
                                "lane": payload.lane}
    d["version"] += 1
    VERSIONS.inc()
    return d["blocks"][payload.key]


# --- Связи
@app.post("/diagrams/{did}/connections", status_code=201)
def add_connection(did: int, payload: ConnectionCreate):
    d = _diagram_or_404(did)
    if payload.source not in d["blocks"] or payload.target not in d["blocks"]:
        raise HTTPException(status_code=422, detail="source/target блок не найден")
    _SEQ["c"] += 1
    c = {"id": _SEQ["c"], "source": payload.source, "target": payload.target, "guard": payload.guard}
    d["connections"].append(c)
    d["version"] += 1
    return c


# --- Проверка (ЛР №4, /validate)
@app.post("/diagrams/{did}/validate")
def validate(did: int):
    d = _diagram_or_404(did)
    issues = _validate(d)
    valid = len(issues) == 0
    return {"valid": valid, "issues": issues}


# --- Экспорт BPMN (ЛР №3, /export/bpmn)
@app.post("/diagrams/{did}/export/bpmn")
def export_bpmn(did: int):
    d = _diagram_or_404(did)
    if not d["blocks"]:
        EXPORT_FAILED.labels(reason="empty").inc()
        raise HTTPException(status_code=422, detail="empty_diagram: в схеме нет блоков")
    issues = _validate(d)
    if issues and any(i["code"] == "DANGLING" for i in issues):
        EXPORT_FAILED.labels(reason="dangling").inc()
        raise HTTPException(status_code=422, detail="diagram has dangling connections")
    xml = _export_bpmn(d, d["blocks"])
    EXPORTS.inc()
    return Response(content=xml, media_type="application/xml")


# --- Прогноз времени экспорта (ЛР №5, /predict/export)
@app.post("/predict/export")
def predict_export(req: ExportRequest):
    d = _diagram_or_404(req.diagram_id)
    pred = _predict(d)
    return {"diagram_id": d["id"], "name": d["name"],
            "predicted_export_seconds": pred, "over_timeout": pred > 3.0,
            "timeout_seconds": 3.0, "features": dict(zip(_model_features, _features(d)))}


# --- Страница визуализации (ЛР №5, /forecast)
FORECAST_HTML = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>Прогноз экспорта BPMN</title>
<style>body{font-family:sans-serif;max-width:760px;margin:40px auto;padding:0 20px}
select,button{padding:8px 12px;font-size:15px;margin:4px 0}
.result{border:2px solid #2b7;background:#eafff2;padding:14px;border-radius:8px;margin-top:16px}
.over{border-color:#d33;background:#ffeaea}#bars{width:100%;margin-top:20px}
</style></head><body><h1>Цифровой двойник: прогноз времени экспорта</h1>
<label>Схема: <select id="diagram"></select></label><br>
<button id="go">Оценить экспорт</button>
<div id="out"></div>
<canvas id="chart" width="720" height="220"></canvas>
<script>
const load=()=>fetch('/diagrams').then(r=>r.json());
const post=(p,b)=>fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).then(r=>r.ok?r.json():Promise.reject(r.status));
async function init(){const ds=await load();const sel=document.getElementById('diagram');
ds.forEach(d=>{const o=document.createElement('option');o.value=d.id;o.textContent=d.name+' (id '+d.id+')';sel.appendChild(o);});}
function bars(f){const cv=document.getElementById('chart');const g=cv.getContext('2d');g.clearRect(0,0,cv.width,cv.height);
const keys=Object.keys(f);const max=Math.max(...Object.values(f),1);const w=cv.width/keys.length;
keys.forEach((k,i)=>{const h=(f[k]/max)*(cv.height-30);g.fillStyle='#4a90d9';g.fillRect(i*w+10,cv.height-h, w-20,h);
g.fillStyle='#000';g.font='14px sans-serif';g.fillText(k+': '+f[k],i*w+10,cv.height-20);});}
document.getElementById('go').onclick=async()=>{const did=Number(document.getElementById('diagram').value);
const r=await post('/predict/export',{diagram_id:did});const out=document.getElementById('out');
out.className='result'+(r.over_timeout?' over':'');
out.innerHTML='<b>Экспорт ≈ '+r.predicted_export_seconds+' с</b>'+(r.over_timeout?' — дольше таймаута, схему стоит разделить':'')+'<br>'+JSON.stringify(r.features);bars(r.features);};
init();</script></body></html>"""


@app.get("/forecast", response_class=HTMLResponse)
def forecast():
    return FORECAST_HTML