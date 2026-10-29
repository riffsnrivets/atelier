@echo off
rem Atelier minimal install (checks + atelier/atolye command). Same options as kur.py, e.g. kur.bat --atelier C:\Project
rem Atelier kisa kurulum. kur.py ile ayni secenekler, ornek: kur.bat --atolye C:\Proje
rem Step-by-step setup with a window / pencereli adim adim kurulum: kurulum.bat
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0kur.py" %*
) else (
    python "%~dp0kur.py" %*
)
rem Keep the window open when double-clicked / cift tiklamayla acildiysa pencere kapanmasin
if "%~1"=="" pause
