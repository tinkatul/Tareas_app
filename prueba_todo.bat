@echo off
title Prueba Microsoft To Do
echo.
echo  Instalando la libreria de Microsoft (msal)...
where py >NUL 2>NUL
if %errorlevel%==0 (
    py -m pip install --upgrade --quiet msal
    py "%~dp0prueba_todo.py"
) else (
    python -m pip install --upgrade --quiet msal
    python "%~dp0prueba_todo.py"
)
