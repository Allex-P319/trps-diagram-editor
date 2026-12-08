"""Обучение модели линейной регрессии (ЛР №5)."""
import joblib
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import cross_val_score, train_test_split

FEATURES = ["blocks", "connections", "subprocesses", "lanes"]
data = pd.read_csv("data/export.csv")
X, y = data[FEATURES], data["export_seconds"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=12)
model = LinearRegression().fit(X_train, y_train)
pred = model.predict(X_test)
print("R2:   %.3f" % r2_score(y_test, pred))
print("MAE:  %.2f с" % mean_absolute_error(y_test, pred))
print("RMSE: %.2f с" % mean_squared_error(y_test, pred) ** 0.5)
print("CV R2: %.3f" % cross_val_score(model, X, y, cv=5).mean())
print("Коэффициенты:", dict(zip(FEATURES, model.coef_.round(4))))
joblib.dump({"model": model, "features": FEATURES}, "models/export_model.joblib")
print("Модель сохранена в models/export_model.joblib")