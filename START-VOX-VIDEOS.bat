@echo off
setlocal enabledelayedexpansion
title VOX Videos
cd /d "%~dp0"
set PYTHONUTF8=1

echo  VOX VIDEOS
echo  -----------------------------------------

REM ---------------------------------------------------------------------
REM Qual Python roda o motor.
REM
REM Nenhum caminho de maquina mora neste arquivo: ele seria errado em
REM qualquer outro computador. A ordem de procura e:
REM
REM   1. _python\            Python embutido, e assim que o instalador entrega
REM   2. .venv\              ambiente criado dentro da propria pasta
REM   3. python-ref.txt      arquivo de UMA linha com o caminho de um Python
REM                          que ja tenha as dependencias. Serve para quem
REM                          desenvolve e nao quer duplicar 2 GB de pacotes.
REM                          Fica fora do controle de versao.
REM   4. VOX_PYTHON          variavel de ambiente, para mandar na mao
REM ---------------------------------------------------------------------
set PY=
if exist "_python\python.exe"        set PY=%CD%\_python\python.exe
if not defined PY if exist ".venv\Scripts\python.exe" set PY=%CD%\.venv\Scripts\python.exe
if not defined PY if exist "python-ref.txt" (
  for /f "usebackq delims=" %%L in ("python-ref.txt") do if not defined PY if exist "%%~L" set PY=%%~L
)
if not defined PY if defined VOX_PYTHON if exist "%VOX_PYTHON%" set PY=%VOX_PYTHON%

if not defined PY (
  echo  [ERRO] Nenhum Python com as dependencias foi encontrado.
  echo.
  echo  Para preparar esta pasta, rode uma vez:
  echo      python -m venv .venv
  echo      .venv\Scripts\python -m pip install -r requirements.txt
  echo.
  echo  Ou crie python-ref.txt com o caminho de um Python que ja tenha
  echo  os pacotes de requirements.txt.
  pause & exit /b 1
)

where /q node || ( echo  [ERRO] Node.js nao encontrado no PATH & pause & exit /b 1 )

REM O FFmpeg NAO e procurado aqui: motor\caminhos.py ja olha em _ffmpeg\bin,
REM na variavel VOX_FFMPEG_DIR, nas instalacoes do WinGet e no PATH. Repetir
REM a busca no .bat so criava um segundo lugar para ficar desatualizado.
"%PY%" -c "import sys; sys.path.insert(0,'motor'); import caminhos; sys.exit(0 if caminhos.tem_ffmpeg() else 1)"
if errorlevel 1 (
  echo  [ERRO] FFmpeg nao encontrado.
  echo  Coloque-o em _ffmpeg\bin, ou instale e deixe no PATH.
  pause & exit /b 1
)

if not exist "frontend\node_modules" ( echo  Instalando dependencias do frontend... & pushd frontend & call npm install & popd )

REM O app roda a partir do build otimizado, servido pelo proprio backend na
REM porta 8000. Antes o atalho abria a 3000, que e o servidor de
REM DESENVOLVIMENTO do Vite: codigo sem minificar, mapas de fonte e um
REM processo Node a mais disputando a CPU. Nesta maquina isso pesa de verdade.
REM A 3000 continua existindo para mexer no codigo: "npm run dev" em frontend.
if not exist "frontend\dist\index.html" (
  echo  Preparando a interface pela primeira vez, demora um pouco...
  pushd frontend & call npm run build & popd
)

echo  [ok] Python, Node e FFmpeg
echo.
echo  Iniciando VOX Videos...
start "VOX Videos" /min cmd /c ""%PY%" backend\app.py"

echo  Aguardando o servico subir...
%SystemRoot%\System32\timeout.exe /t 6 /nobreak >nul
start "" http://localhost:8000

echo.
echo  VOX Videos no ar: http://localhost:8000
echo  Para encerrar, use STOP-VOX-VIDEOS.bat
echo.
pause
