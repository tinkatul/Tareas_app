@echo off
title Tareas Widget - instalar librerias
echo.
echo  Instalando las librerias de Tareas Widget...
echo  (Google Calendar + icono junto al reloj)
echo.

set PAQUETES=google-api-python-client google-auth-oauthlib pystray pillow

rem Primero con el lanzador "py" (el mismo que abre los .pyw); si no esta, con "python"
where py >nul 2>nul
if %errorlevel%==0 (
    py -m pip install --upgrade %PAQUETES%
) else (
    python -m pip install --upgrade %PAQUETES%
)

echo.
if %errorlevel%==0 (
    echo  ============================================
    echo   LISTO. Todo instalado correctamente.
    echo   Cerra el widget con la X y volvelo a abrir.
    echo  ============================================
) else (
    echo  ============================================
    echo   Hubo un error. Saca una captura de esta
    echo   ventana para ver que paso.
    echo  ============================================
)
echo.
pause
