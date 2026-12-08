"""Gera o instalador de UM arquivo so, para o cliente baixar e clicar.

    python gerar_instalador.py --link "https://.../VOX-Videos-instalador.zip"

O que sai: `_pacote/VOX-Videos-Instalador.bat`, de poucos KB. O cliente
baixa esse arquivo, da dois cliques, e ele faz o resto -- baixa o editor,
descompacta e instala, sem o cliente descompactar nada na mao.

POR QUE UM .BAT E NAO UM .EXE: o Windows traz o IExpress, que empacota
tudo num .exe; nos testes ele extraiu os arquivos certos mas nunca disparou
o comando de instalacao, e sem codigo-fonte nao da para saber por que. Um
.bat faz o mesmo trabalho, e da para ler, testar e corrigir. Um .exe
assinado continua sendo o caminho melhor -- exige comprar um certificado,
que tambem resolveria o aviso do SmartScreen.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent

MODELO = r'''@echo off
setlocal enabledelayedexpansion
title Instalar VOX Videos
color 0B
cd /d "%TEMP%"

REM As aspas no SET sao obrigatorias: um link do Google Drive tem "&"
REM (uc?export=download&id=...), e sem aspas o cmd corta a linha ali e
REM tenta executar "id=..." como se fosse um comando.
set "LINK=@@LINK@@"
set PADRAO=%USERPROFILE%\VOX Videos
set BAIXADO=%TEMP%\VOX-Videos-pacote.zip

cls
echo.
echo   ==========================================
echo      V O X   V I D E O S
echo   ==========================================
echo.
echo   Este instalador baixa e prepara tudo sozinho.
echo   Voce nao precisa descompactar nada.
echo.
echo   Onde voce quer instalar?
echo.
echo   Aperte Enter para usar:
echo     %PADRAO%
echo.
echo   Ou digite outra pasta (ex: D:\VOX-Videos) e aperte Enter.
echo   Se os seus videos ficam em outro disco, prefira esse disco.
echo.
set "DESTINO="
set /p DESTINO="  Pasta: "
if "%DESTINO%"=="" set "DESTINO=%PADRAO%"
set DESTINO=%DESTINO:"=%

echo.
echo   Instalando em: %DESTINO%
echo.

if not exist "%DESTINO%" (
  mkdir "%DESTINO%" 2>nul
  if errorlevel 1 (
    echo   [ERRO] Nao consegui criar essa pasta. Escolha outra.
    echo.
    pause & exit /b 1
  )
)

REM --------------------------------------------------------------------
REM Baixar. O curl.exe vem no Windows 10 desde 2018; o PowerShell e a
REM reserva para instalacoes antigas.
REM --------------------------------------------------------------------
echo   [1 de 2] Baixando o editor (cerca de 13 MB)...
if exist "%BAIXADO%" del /q "%BAIXADO%" 2>nul
curl.exe -L --fail --progress-bar -o "%BAIXADO%" "%LINK%"
if errorlevel 1 (
  echo           tentando por outro caminho...
  powershell -NoProfile -Command ^
    "try{[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%LINK%' -OutFile '%BAIXADO%' -UseBasicParsing; exit 0}catch{Write-Host $_.Exception.Message; exit 1}"
  if errorlevel 1 goto :sem_internet
)

REM Um erro de hospedagem costuma devolver uma pagina de HTML com nome de
REM .zip. Sem esta conferencia o cliente so descobriria na hora de
REM descompactar, com uma mensagem que nao diz nada.
for %%A in ("%BAIXADO%") do set TAM=%%~zA
if !TAM! LSS 1000000 (
  echo.
  echo   [ERRO] O arquivo baixado veio incompleto ^(!TAM! bytes^).
  echo          O link pode ter expirado. Peca um link novo ao suporte.
  echo.
  pause & exit /b 1
)

REM --------------------------------------------------------------------
REM Descompactar. Expand-Archive e nao tar: o tar do Windows le "D:\x"
REM como se "D" fosse um servidor de rede e falha com
REM "Cannot connect to D: resolve failed".
REM --------------------------------------------------------------------
echo   [2 de 2] Preparando os arquivos...
powershell -NoProfile -Command ^
  "try{Expand-Archive -LiteralPath '%BAIXADO%' -DestinationPath '%DESTINO%' -Force; exit 0}catch{Write-Host $_.Exception.Message; exit 1}"
if errorlevel 1 (
  echo.
  echo   [ERRO] Nao consegui abrir o pacote.
  echo          Verifique se ha espaco em disco e tente de novo.
  echo.
  pause & exit /b 1
)

REM O zip tem uma pasta VOX-Videos dentro; sobe o conteudo um nivel
if exist "%DESTINO%\VOX-Videos\INSTALAR.bat" (
  robocopy "%DESTINO%\VOX-Videos" "%DESTINO%" /E /MOVE /NFL /NDL /NJH /NJS /NC /NS >nul
  rd /s /q "%DESTINO%\VOX-Videos" 2>nul
)

del /q "%BAIXADO%" 2>nul

if not exist "%DESTINO%\INSTALAR.bat" (
  echo.
  echo   [ERRO] O pacote chegou incompleto. Baixe o instalador de novo.
  echo.
  pause & exit /b 1
)

echo.
echo   Pronto. Agora vem a instalacao, que leva de 5 a 15 minutos.
echo.
%SystemRoot%\System32\timeout.exe /t 3 /nobreak >nul 2>nul

cd /d "%DESTINO%"
call "%DESTINO%\INSTALAR.bat"
exit /b %errorlevel%

:sem_internet
echo.
echo   [ERRO] Nao consegui baixar o editor.
echo.
echo          Confira a conexao com a internet e tente de novo.
echo          Se estiver numa rede de empresa, o acesso pode estar
echo          bloqueado -- tente de outra rede.
echo.
pause
exit /b 1
'''


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--link", required=True,
                    help="endereco direto do .zip (tem de baixar o arquivo, "
                         "nao abrir uma pagina)")
    ap.add_argument("--out", type=Path,
                    default=RAIZ / "_pacote" / "VOX-Videos-Instalador.bat")
    a = ap.parse_args()

    link = a.link.strip()
    if not re.match(r"^https?://", link):
        raise SystemExit("o link tem de comecar com http:// ou https://")
    if "%" in link:
        raise SystemExit("link com %% quebra o arquivo .bat; use um link sem "
                         "codificacao percentual")
    if '"' in link or "^" in link:
        raise SystemExit("link com aspas ou ^ nao cabe num .bat")

    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(MODELO.replace("@@LINK@@", link), encoding="ascii",
                     newline="\r\n")
    print("Instalador gerado: %s  (%.1f KB)"
          % (a.out, a.out.stat().st_size / 1024))
    print()
    print("Mande ESTE arquivo para o cliente. Ele da dois cliques e pronto.")
    print("O .zip tem de continuar no ar neste endereco:")
    print("  %s" % link)
    return 0


if __name__ == "__main__":
    sys.exit(main())
