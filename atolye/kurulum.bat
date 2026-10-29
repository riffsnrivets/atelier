@echo off
rem Atolye kurulum yardimcisi: hangi araclari kullanacagini sorar, eksikleri ve komutlarini listeler.
rem Ornek: kurulum.bat --araclar claude,codex --uygula
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0kurulum.py" %*
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python bulunamadi. Once Python 3.10+ kur: winget install -e --id Python.Python.3.12
    ) else (
        python "%~dp0kurulum.py" %*
    )
)
if "%~1"=="" pause
