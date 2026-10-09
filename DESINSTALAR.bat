@echo off
setlocal
title Desinstalar VOX Videos
cd /d "%~dp0"
color 0E

echo.
echo   ==========================================
echo      Desinstalar o VOX Videos
echo   ==========================================
echo.
echo   Nada foi instalado no Windows, entao desinstalar e so apagar o
echo   que foi baixado. Este script remove:
echo.
echo     - o Python e as bibliotecas  (_python)
echo     - o FFmpeg                   (_ffmpeg)
echo     - os modelos de recorte      (_modelos)
echo     - a interface construida     (frontend\dist)
echo     - o atalho da area de trabalho
echo     - a chave de API e a licenca do cofre do Windows
echo.
echo   NAO remove os seus videos nem os seus projetos, que ficam em:
echo     %CD%\projects
echo.
echo   Para apagar tambem os projetos, apague essa pasta na mao depois.
echo.
set /p OK="  Digite SIM para continuar: "
if /i not "%OK%"=="SIM" ( echo. & echo   Cancelado. Nada foi alterado. & pause & exit /b 0 )

echo.
echo   Removendo a chave e a licenca do cofre...
REM Isto precisa acontecer ANTES de apagar o Python: e ele que fala com o
REM cofre do Windows. Na ordem inversa, as credenciais ficariam para tras,
REM invisiveis, na maquina de quem desinstalou.
if exist "_python\python.exe" (
  "_python\python.exe" -c "import sys; sys.path.insert(0,'backend'); sys.path.insert(0,'motor'); import cofre; cofre.remover_chave(); cofre.remover_licenca(); print('   removidas')" 2>nul
  if errorlevel 1 echo    [aviso] nao consegui limpar o cofre automaticamente.
) else (
  echo    [aviso] Python ja nao esta aqui. Para remover a chave na mao:
  echo            Painel de Controle ^> Gerenciador de Credenciais ^>
  echo            Credenciais do Windows ^> procure por "VOX Videos"
)

echo   Apagando os componentes baixados...
for %%D in (_python _ffmpeg _modelos _instalacao _tmp _uso) do (
  if exist "%%D" ( rd /s /q "%%D" & echo    %%D )
)
if exist "frontend\dist" ( rd /s /q "frontend\dist" & echo    frontend\dist )
if exist "frontend\node_modules" ( rd /s /q "frontend\node_modules" & echo    frontend\node_modules )
if exist "_elementos\cache" ( rd /s /q "_elementos\cache" & echo    _elementos\cache )

echo   Removendo o atalho...
powershell -NoProfile -Command ^
  "$a=[Environment]::GetFolderPath('Desktop')+'\VOX Videos.lnk'; if(Test-Path $a){Remove-Item $a -Force}" 2>nul

echo.
echo   ==========================================
echo      Pronto.
echo   ==========================================
echo.
if exist "projects" (
  echo   Seus projetos continuam em:
  echo     %CD%\projects
  echo.
  echo   Para remover tudo, apague a pasta inteira do editor.
) else (
  echo   Para remover o que sobrou, apague a pasta inteira do editor.
)
echo.
pause
