"""Заполнение демо-данных через API (Python корректно работает с UTF-8)."""
import httpx

B = "http://trps-app:8000"
c = httpx.Client(base_url=B, timeout=30)


def mk(name, blocks, conns):
    r = c.post("/diagrams", json={"name": name})
    assert r.status_code in (200, 201), (name, r.text)
    did = r.json()["id"] if isinstance(r.json().get("id"), int) else r.json()["id"]
    for key, kind, title, lane in blocks:
        rr = c.post(f"/diagrams/{did}/blocks", json={"key": key, "kind": kind, "title": title, "lane": lane})
        if rr.status_code not in (200, 201):
            print("block err", key, rr.status_code, rr.text)
    for s, t in conns:
        rr = c.post(f"/diagrams/{did}/connections", json={"source": s, "target": t})
        if rr.status_code not in (200, 201):
            print("conn err", s, t, rr.status_code, rr.text)
    print("OK id=", did, name, "blocks=", len(blocks), "conns=", len(conns))
    return did


# Схема 1 — простая валидная
id1 = mk(
    "Обработка заявки",
    [("start", "start", "Начало", 1), ("task", "action", "Проверить заявку", 1),
     ("task2", "action", "Выполнить", 1), ("end", "end", "Конец", 1)],
    [("start", "task"), ("task", "task2"), ("task2", "end")],
)

# Схема 2 — большая, с подпроцессами
blocks2 = [("start", "start", "Начало", 1)]
conns2 = []
for i in range(1, 4):
    blocks2.append((f"sub{i}", "subprocess", f"Подпроцесс {i}", 2))
    conns2.append(("start", f"sub{i}"))
for i in range(1, 11):
    blocks2.append((f"a{i}", "action", f"Действие {i}", 1))
    for sub in (1, 2, 3):
        conns2.append((f"sub{sub}", f"a{i}"))
blocks2.append(("end", "end", "Конец", 1))
conns2.append(("a10", "end"))
id2 = mk("Большой процесс", blocks2, conns2)

# Схема 3 — с дефектом (для валидации ЛР4)
id3 = mk("Схема с тупиком", [("start", "start", "Начало", 1), ("task", "action", "Одинокий блок", 1)],
         [("start", "task")])

print("=== Валидация схемы 3 (ожидается DEAD_END) ===")
print(c.post(f"/diagrams/{id3}/validate").json())
print("=== Экспорт схемы 1 BPMN ===")
r = c.post(f"/diagrams/{id1}/export/bpmn")
print(r.status_code, r.headers.get("content-type"))
print(r.text[:200])
print("=== Прогноз схемы 2 ===")
print(c.post("/predict/export", json={"diagram_id": id2}).json())
print("=== Схемы ===")
print(c.get("/diagrams").json())
print("=== /health ===")
print(c.get("/health").json())