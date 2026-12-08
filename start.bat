@echo off
REM ============================================================
REM  ТРПС — поднять весь проект за одну команду (ЛР №3-5)
REM  Запусти этот файл двойным кликом (или в PowerShell: .\start.bat)
REM ============================================================
cd /d "%~dp0"
echo Запускаю Docker сервисы...
docker compose up --build -d
echo.
echo Жду готовность API (10 сек)...
timeout /t 10 /nobreak >nul
echo Заполняю демо-данные...
docker cp scripts\seed.py trps-app:/app/seed.py >nul 2>&1
docker exec trps-app python seed.py >nul 2>&1
echo.
echo ============================================================
echo   ГОТОВО! Открой в браузере:
echo   Swagger:     http://localhost:8001/docs
echo   Прогноз:    http://localhost:8001/forecast
echo   Prometheus: http://localhost:9090
echo   Grafana:    http://localhost:3000   (admin / admin)
echo ============================================================
pause