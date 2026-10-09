@echo off
setlocal enabledelayedexpansion
title Instalar VOX Videos
cd /d "%~dp0"
color 0B

REM ===========================================================================
REM Instalador do VOX Videos.
REM
REM Duplo clique e esperar. Nenhum comando para digitar, nada instalado no
REM sistema: tudo fica dentro desta pasta, e desinstalar e apagar a pasta.
REM
REM O instalador funciona de dois jeitos, sozinho:
REM
REM   OFFLINE  se _python\ e _ffmpeg\ ja vierem junto no pacote, ele so
REM            monta o ambiente. Nao precisa de internet.
REM   ONLINE   se nao vierem, ele baixa do site oficial de cada um.
REM
REM Por que Python "embutido" e nao instalado no Windows: o cliente nao pode
REM ficar com um Python no sistema por causa deste editor, nem ver uma tela de
REM instalacao que ele nao pediu. Embutido, o Python existe so aqui dentro.
REM ===========================================================================

set PYVER=3.12.10
set PYZIP=python-%PYVER%-embed-amd64.zip
set PYURL=https://www.python.org/ftp/python/%PYVER%/%PYZIP%
set PIPURL=https://bootstrap.pypa.io/get-pip.py
set FFURL=https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-full.7z
set FFZIPURL=https://github.com/GyanD/codexffmpeg/releases/download/8.0/ffmpeg-8.0-full_build.zip

set TMPD=_instalacao
if not exist "%TMPD%" mkdir "%TMPD%"
set LOG=%TMPD%\instalacao.log
echo Instalacao iniciada em %DATE% %TIME% > "%LOG%"

cls
echo.
echo   ==========================================
echo      V O X   V I D E O S  -  instalacao
echo   ==========================================
echo.
echo   Isso leva de 5 a 15 minutos, dependendo da internet.
echo   Pode deixar rodando e voltar depois.
echo.
echo   Nada e instalado no Windows. Tudo fica nesta pasta:
echo   %CD%
echo.

REM --------------------------------------------------------------- 1 de 5 ---
echo   [1 de 5] Preparando o Python...

set PY=
if exist "_python\python.exe" (
  set PY=%CD%\_python\python.exe
  echo           ja estava pronto.
) else (
  echo           baixando ^(cerca de 11 MB^)...
  call :baixar "%PYURL%" "%TMPD%\%PYZIP%"
  if errorlevel 1 goto :sem_internet
  if not exist "_python" mkdir "_python"
  call :extrair "%TMPD%\%PYZIP%" "_python"
  if errorlevel 1 ( echo   [ERRO] nao deu para abrir o pacote do Python. & goto :falhou )

  REM O Python embutido vem com o "import site" desligado. Sem ligar, o pip
  REM instala os pacotes e o Python nao os enxerga -- o erro aparece so la na
  REM frente, como "No module named fastapi", sem relacao aparente com isto.
  for %%F in ("_python\python*._pth") do (
    powershell -NoProfile -Command ^
      "(Get-Content '%%~fF') -replace '^#\s*import site','import site' | Set-Content '%%~fF'" >>"%LOG%" 2>&1
  )

  echo           instalando o gerenciador de pacotes...
  call :baixar "%PIPURL%" "%TMPD%\get-pip.py"
  if errorlevel 1 goto :sem_internet
  "%CD%\_python\python.exe" "%TMPD%\get-pip.py" --no-warn-script-location >>"%LOG%" 2>&1
  if errorlevel 1 ( echo   [ERRO] o gerenciador de pacotes falhou. & goto :falhou )
  set PY=%CD%\_python\python.exe
)

REM --------------------------------------------------------------- 2 de 5 ---
echo   [2 de 5] Instalando as bibliotecas ^(cerca de 780 MB, demora^)...
"%PY%" -c "import fastapi, numpy, onnxruntime, rembg, faster_whisper, cv2, svglib" >nul 2>&1
if not errorlevel 1 (
  echo           ja estavam instaladas.
) else (
  "%PY%" -m pip install --no-warn-script-location -r requirements.txt >>"%LOG%" 2>&1
  if errorlevel 1 (
    echo   [ERRO] a instalacao das bibliotecas falhou.
    echo          o detalhe esta em: %LOG%
    goto :falhou
  )
  echo           pronto.
)

REM --------------------------------------------------------------- 3 de 5 ---
echo   [3 de 5] Preparando o FFmpeg...
"%PY%" -c "import sys; sys.path.insert(0,'motor'); import caminhos; sys.exit(0 if caminhos.tem_ffmpeg() else 1)" >nul 2>&1
if not errorlevel 1 (
  echo           ja estava disponivel.
) else (
  echo           baixando ^(cerca de 220 MB^)...
  call :baixar "%FFZIPURL%" "%TMPD%\ffmpeg.zip"
  if errorlevel 1 goto :sem_internet
  echo           descompactando...
  if not exist "%TMPD%\ff" mkdir "%TMPD%\ff"
  call :extrair "%TMPD%\ffmpeg.zip" "%TMPD%\ff"
  if errorlevel 1 ( echo   [ERRO] nao deu para abrir o pacote do FFmpeg. & goto :falhou )
  if not exist "_ffmpeg\bin" mkdir "_ffmpeg\bin"
  for /r "%TMPD%\ff" %%F in (ffmpeg.exe ffprobe.exe) do copy /y "%%F" "_ffmpeg\bin\" >>"%LOG%" 2>&1
  if not exist "_ffmpeg\bin\ffmpeg.exe" ( echo   [ERRO] o FFmpeg nao apareceu onde devia. & goto :falhou )
  echo           pronto.
)

REM --------------------------------------------------------------- 4 de 5 ---
REM A interface deve vir PRONTA no pacote. Construir exige Node.js, que e
REM ferramenta de programador: o cliente nao tem motivo para instalar.
echo   [4 de 5] Preparando a interface...
if exist "frontend\dist\index.html" (
  echo           ja estava pronta.
) else (
  where /q node
  if errorlevel 1 (
    echo   [ERRO] a interface nao veio pronta neste pacote.
    echo          baixe o pacote completo, ou instale o Node.js e rode de novo.
    goto :falhou
  )
  echo           construindo ^(so desta vez^)...
  pushd frontend
  if not exist "node_modules" call npm install >>"%LOG%" 2>&1
  call npm run build >>"%LOG%" 2>&1
  popd
  if not exist "frontend\dist\index.html" ( echo   [ERRO] a interface nao foi construida. & goto :falhou )
  echo           pronto.
)

REM --------------------------------------------------------------- 5 de 5 ---
echo   [5 de 5] Baixando o modelo de recorte ^(4,6 MB^)...
"%PY%" -c "import sys; sys.path.insert(0,'backend'); sys.path.insert(0,'motor'); import matte; (matte.disponivel() or matte.baixar())" >>"%LOG%" 2>&1
if errorlevel 1 (
  echo           nao deu agora -- sem problema, ele baixa no primeiro uso.
) else (
  echo           pronto.
)

REM ------------------------------------------------------------ conferencia -
echo.
echo   Conferindo...
"%PY%" motor\conferir.py
if errorlevel 1 (
  echo.
  echo   [ERRO] A instalacao terminou incompleta -- veja acima o que falhou.
  echo          Rode este instalador de novo. Se repetir, mande o arquivo
  echo          %LOG% para o suporte.
  goto :falhou
)


REM --------------------------------------------------------------- atalho ---
REM O icone e opcional: apontar para um .ico que nao existe deixa o atalho
REM com o icone generico de arquivo de lote, que parece instalacao quebrada.
powershell -NoProfile -Command ^
  "$a=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\VOX Videos.lnk'); $a.TargetPath='%CD%\START-VOX-VIDEOS.bat'; $a.WorkingDirectory='%CD%'; $i='%CD%\_elementos\vox.ico'; if(Test-Path $i){$a.IconLocation=$i}; $a.Save()" >>"%LOG%" 2>&1

rd /s /q "%TMPD%" 2>nul

cls
echo.
echo   ==========================================
echo      VOX VIDEOS instalado.
echo   ==========================================
echo.
echo   Criei o atalho "VOX Videos" na sua area de trabalho.
echo   E so clicar nele para abrir o editor.
echo.
echo   Para abrir agora, aperte qualquer tecla.
echo.
pause >nul
start "" "%CD%\START-VOX-VIDEOS.bat"
exit /b 0

REM =========================================================== subrotinas ===
:baixar
REM %1 = endereco   %2 = onde salvar
REM curl.exe vem no Windows 10 desde 2018; o PowerShell e a reserva.
curl.exe -L --fail --silent --show-error -o %2 %1 >>"%LOG%" 2>&1
if not errorlevel 1 exit /b 0
powershell -NoProfile -Command ^
  "try{[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri %1 -OutFile %2 -UseBasicParsing; exit 0}catch{exit 1}" >>"%LOG%" 2>&1
exit /b %errorlevel%

:extrair
REM %1 = arquivo zip (caminho RELATIVO)   %2 = pasta de destino
REM
REM O tar do Windows e o bsdtar, que le um caminho com letra de drive como
REM se a letra fosse um HOST de rede -- a sintaxe host:caminho do tar
REM classico. Com caminho absoluto ele falhava com
REM   tar: Cannot connect to D: resolve failed
REM sem nenhuma pista de que o problema fosse a letra do drive. Por isso
REM tudo aqui e relativo, e o PowerShell fica de reserva.
REM
REM MEDIDO em 08/10/2026 com o zip do FFmpeg 8.0 (220 MB): mesmo com
REM caminho relativo o tar deste Windows recusa o arquivo com "This
REM does not look like a tar archive" -- ele nao reconhece o formato
REM zip, nao e o bug da letra de unidade. Na pratica o PowerShell
REM SEMPRE atende, e extraiu 568 MB em 9 s. Por isso a mensagem nao
REM fala em falha: para o cliente isto e o caminho normal, nao um erro.
tar -xf %1 -C %2 >>"%LOG%" 2>&1
if not errorlevel 1 exit /b 0
echo           usando o descompactador do Windows...
powershell -NoProfile -Command ^
  "try{Expand-Archive -LiteralPath %1 -DestinationPath %2 -Force; exit 0}catch{exit 1}" >>"%LOG%" 2>&1
exit /b %errorlevel%

:sem_internet
echo.
echo   [ERRO] Nao consegui baixar os arquivos necessarios.
echo.
echo          Confira a conexao com a internet e rode este instalador
echo          de novo. O que ja foi baixado e aproveitado, nao recomeca
echo          do zero.
echo.
goto :falhou

:falhou
echo.
echo   A instalacao nao terminou. Nada foi alterado no seu Windows.
echo   O relatorio completo esta em:
echo   %LOG%
echo.
pause
exit /b 1
