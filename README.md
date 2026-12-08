# Редактор диаграмм деятельности (ТРПС, вариант 12)

Сквозной проект курса «Технологии разработки программных средств».

- FASTAPI REST API: схемы, блоки, связи, валидация, экспорт BPMN
- Docker + docker-compose: app, PostgreSQL, Prometheus, Grafana
- Метрики Prometheus и дашборд Grafana
- Цифровой двойник: линейная регрессия, маршрут /predict/export, страница /forecast

## Запуск (Docker)

```bash
docker compose up --build -d
```

- Swagger: http://localhost:8000/docs
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (admin / admin)
- Прогноз: http://localhost:8000/forecast

## Локальный запуск без Docker

```bash
pip install -r requirements.txt
python scripts/make_dataset.py
python scripts/train.py
uvicorn app.main:app --reload --port 8000
```

## Тесты (ЛР №4)

```bash
pytest tests/ -q
```