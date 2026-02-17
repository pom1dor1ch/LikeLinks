@echo off
echo.

chcp 65001 > nul

cd /d "%~dp0"
cd project

title Консоль ChatReposter

if not exist "main.py" (
    echo Ошибка: Файл main.py не найден в текущей директории!
    pause
    exit /b 1
)

reg add HKCU\Console /v QuickEdit /t REG_DWORD /d 0 /f >nul 2>&1
echo Быстрое редактирование консоли отключено

python main.py
if %errorlevel% neq 0 (
    echo Ошибка при запуске main.py
    pause
    exit /b %errorlevel%
)

:: Восстанавливаем настройки консоли (опционально)
reg add HKCU\Console /v QuickEdit /t REG_DWORD /d 1 /f >nul 2>&1

echo.
pause