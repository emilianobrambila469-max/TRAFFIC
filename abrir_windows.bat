@echo off
rem Abre la ventana de TRAFFIC sin dejar una consola abierta.
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw TRAFFIC.pyw & exit /b)
where pythonw >nul 2>nul && (start "" pythonw TRAFFIC.pyw & exit /b)
echo No se encontro Python. Instalalo desde https://www.python.org/downloads/
echo y marca la casilla "Add Python to PATH".
pause
