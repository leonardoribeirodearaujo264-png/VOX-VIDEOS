@echo off
title VOX Videos - encerrar
echo  Encerrando VOX Videos...

for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:"LISTENING" ^| findstr ":8000 "') do (
  echo  backend  PID %%p
  taskkill /F /PID %%p >nul 2>&1
)
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:"LISTENING" ^| findstr ":3000 "') do (
  echo  frontend PID %%p
  taskkill /F /PID %%p >nul 2>&1
)
echo  Encerrado.
timeout /t 2 /nobreak >nul
