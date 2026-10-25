@echo off
rem Atolye kurulumu. kur.py ile ayni secenekleri alir, ornek: kur.bat --atolye C:\Proje
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0kur.py" %*
) else (
    python "%~dp0kur.py" %*
)
rem Cift tiklamayla acildiysa pencere kapanmasin
if "%~1"=="" pause
