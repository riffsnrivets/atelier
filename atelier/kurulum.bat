@echo off
rem Atelier setup / kurulum. Double-click: setup wizard window. Terminal mode: kurulum.bat --console
rem Cift tiklama: pencereli sihirbaz. Terminal: kurulum.bat --konsol [kurulum.py secenekleri]
setlocal EnableExtensions
set "HERE=%~dp0"
set "PY="

call :find_python
if not defined PY (
    echo Python 3.10+ not found. / Python 3.10+ bulunamadi.
    where winget >nul 2>nul
    if errorlevel 1 (
        echo Install Python from https://www.python.org/downloads/ and run this file again.
        echo Python'u https://www.python.org/downloads/ adresinden kurup bu dosyayi yeniden calistir.
        pause
        exit /b 1
    )
    choice /C YN /M "Install Python with winget now? / Python winget ile simdi kurulsun mu? (Y=evet, N=hayir)"
    if errorlevel 2 exit /b 1
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    call :find_python
    if not defined PY (
        echo Python was installed. Close this window and run kurulum.bat again.
        echo Python kuruldu. Bu pencereyi kapatip kurulum.bat'i yeniden calistir.
        pause
        exit /b 1
    )
)

set "MODE=gui"
for %%A in (%*) do (
    if /I "%%~A"=="--console" set "MODE=console"
    if /I "%%~A"=="--konsol" set "MODE=console"
)
if "%MODE%"=="gui" (
    %PY% -c "import tkinter" >nul 2>nul
    if errorlevel 1 (
        echo tkinter is missing; using the terminal setup. / tkinter yok; terminal kurulumu kullaniliyor.
        set "MODE=console"
    )
)

if "%MODE%"=="gui" (
    rem pythonw: no console window behind the wizard
    if defined PYW (
        start "" %PYW% "%HERE%kurulum_gui.py"
    ) else (
        %PY% "%HERE%kurulum_gui.py"
    )
    exit /b 0
)
%PY% "%HERE%kurulum.py" %*
if "%~1"=="" pause
exit /b %errorlevel%

:find_python
set "PY="
set "PYW="
where py >nul 2>nul && (py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul) && (
    set "PY=py -3"
    where pyw >nul 2>nul && set "PYW=pyw -3"
    exit /b 0
)
for %%P in ("%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" "%WINDIR%\py.exe") do (
    if not defined PY if exist "%%~P" (
        "%%~P" -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY="%%~P" -3"
    )
)
if defined PY exit /b 0
where python >nul 2>nul && (python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul) && (
    set "PY=python"
    where pythonw >nul 2>nul && set "PYW=pythonw"
)
exit /b 0
