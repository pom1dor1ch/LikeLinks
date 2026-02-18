@echo off
setlocal
cd /d "%~dp0"

echo.
echo  =========================================
echo    LikeLinks ^| Build Tool  (single .exe)
echo  =========================================
echo.

:: ── Проверяем config.json до сборки ──────────────────────────────────
if not exist "..\project\config\config.json" (
    echo  [ОШИБКА] Файл не найден:
    echo    ..\project\config\config.json
    echo.
    echo  Скопируйте config.json.example в config.json и заполните поля,
    echo  затем запустите build.bat снова.
    echo.
    pause
    exit /b 1
)
echo  [OK] config.json найден — будет запечён в exe.
echo.

:: ── Проверяем / устанавливаем PyInstaller ────────────────────────────
pip show pyinstaller >nul 2>&1
if %errorlevel% neq 0 (
    echo  [1/2] Устанавливаю PyInstaller...
    pip install pyinstaller
    if %errorlevel% neq 0 goto :error
) else (
    echo  [1/2] PyInstaller OK
)

:: ── Сборка ────────────────────────────────────────────────────────────
echo  [2/2] Сборка LikeLinks.exe...
echo.
pyinstaller likelinks.spec --noconfirm --distpath dist --workpath work
if %errorlevel% neq 0 goto :error

echo.
echo  =========================================
echo    ГОТОВО!
echo    Файл: %~dp0dist\LikeLinks.exe
echo  =========================================
echo.
echo  Отдайте пользователю один файл: dist\LikeLinks.exe
echo  Логи пишутся в logs.log рядом с exe.
echo.
goto :end

:error
echo.
echo  =========================================
echo    ОШИБКА СБОРКИ
echo  =========================================
echo.

:end
pause
endlocal
