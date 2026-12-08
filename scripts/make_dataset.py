"""Генератор синтетического набора данных (ЛР №5)."""
import numpy as np
import pandas as pd

rng = np.random.default_rng(12)
n = 1000
blocks = rng.integers(3, 90, n)
connections = (blocks * rng.uniform(0.8, 1.5, n)).astype(int)
subprocesses = rng.integers(0, 7, n)
lanes = rng.integers(1, 5, n)

base = 0.35 + 0.012 * blocks + 0.009 * connections + 0.45 * subprocesses + 0.08 * lanes
noise = rng.normal(0, 0.23, n)
export_seconds = np.clip(base + noise, 0.1, None)

df = pd.DataFrame({
    "blocks": blocks, "connections": connections,
    "subprocesses": subprocesses, "lanes": lanes,
    "export_seconds": np.round(export_seconds, 3),
})
df.to_csv("data/export.csv", index=False)
print(df.describe().round(3))