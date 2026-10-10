; VOX Videos -- instalador Windows (Inno Setup 6)
;
; Compilar:
;     ISCC.exe /DVersao=1.0.0 instalador\vox.iss
;
; Decisoes que valem explicar:
;
; PrivilegesRequired=lowest  -- instalacao por usuario. Pedir administrador
;   assusta o cliente, trava quem usa computador da empresa, e nao e preciso:
;   nada aqui escreve em Program Files nem no registro da maquina.
;
; DisableDirPage=no -- o cliente ESCOLHE o disco. Sao 1,1 GB, e editor de
;   video costuma estar numa maquina onde o C: e um SSD pequeno. Medido na
;   maquina de desenvolvimento: C: com 0,1 GB livre e D: com 202 GB. Um
;   instalador que fixasse %LOCALAPPDATA% simplesmente nao instalaria.
;
; Os dados do usuario NAO ficam aqui dentro. Projetos vao para a pasta que
; ele escolhe na primeira abertura, configuracao para %APPDATA% e cache para
; %LOCALAPPDATA% -- por isso o desinstalador pode apagar esta pasta inteira
; sem tocar no trabalho dele.

#ifndef Versao
  #define Versao "1.0.0"
#endif

#define Nome      "VOX Videos"
#define Publicador "VOX Videos"
#define ExeNome   "VOX Videos.exe"
#define Raiz      ".."

[Setup]
AppId={{8F3A6C21-5E47-4C9B-9E2D-7A1B4F0D6C83}
AppName={#Nome}
AppVersion={#Versao}
AppVerName={#Nome} {#Versao}
AppPublisher={#Publicador}
VersionInfoVersion={#Versao}

; por usuario: nada de UAC
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

DefaultDirName={autopf}\{#Nome}
DefaultGroupName={#Nome}
DisableDirPage=no
DisableProgramGroupPage=yes
AllowNoIcons=yes

OutputDir={#Raiz}\_pacote
OutputBaseFilename=VOX-Videos-Setup-{#Versao}
SetupIconFile={#Raiz}\_elementos\vox.ico
UninstallDisplayIcon={app}\_elementos\vox.ico
UninstallDisplayName={#Nome}

; LZMA2 no maximo: o conteudo e 1,1 GB e a maior parte comprime bem.
; SolidCompression junta tudo num fluxo so, o que ajuda muito num pacote
; com milhares de arquivos pequenos de Python.
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4

WizardStyle=modern
ShowLanguageDialog=no
DisableWelcomePage=no
LicenseFile={#Raiz}\TERMOS.md

; 1,1 GB instalados, com folga
ExtraDiskSpaceRequired=1200000000
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; --- assinatura de codigo ---
; Pronto e DESLIGADO ate o certificado existir. Para ligar, defina o
; SignTool nas opcoes do ISCC (ou no CI) e tire o comentario:
; SignTool=voxsign
; SignedUninstaller=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na área de trabalho"; \
  GroupDescription: "Atalhos:"

[Files]
; O conteudo vem do pacote ja montado e conferido por empacotar.py --
; inclusive a varredura que recusa cache, licenca de teste e chave de API.
; Os .bat sao o metodo ANTIGO de instalacao (baixavam Python e FFmpeg).
; Quem instala por aqui ja tem tudo. Deixa-los na pasta so daria ao cliente
; uma forma de quebrar a propria instalacao com dois cliques.
Source: "{#Raiz}\_pacote\VOX-Videos\*"; DestDir: "{app}"; \
  Excludes: "INSTALAR.bat,DESINSTALAR.bat,START-VOX-VIDEOS.bat,STOP-VOX-VIDEOS.bat,PENDENCIAS.md"; \
  Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#Nome}"; Filename: "{app}\_python\pythonw.exe"; \
  Parameters: """{app}\vox.pyw"""; WorkingDir: "{app}"; \
  IconFilename: "{app}\_elementos\vox.ico"
Name: "{group}\Desinstalar o {#Nome}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#Nome}"; Filename: "{app}\_python\pythonw.exe"; \
  Parameters: """{app}\vox.pyw"""; WorkingDir: "{app}"; \
  IconFilename: "{app}\_elementos\vox.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\_python\pythonw.exe"; Parameters: """{app}\vox.pyw"""; \
  WorkingDir: "{app}"; Description: "Abrir o {#Nome} agora"; \
  Flags: nowait postinstall skipifsilent

[UninstallDelete]
; O que o app GERA dentro da propria pasta depois da instalacao: o
; desinstalador nao o conhece e deixaria a pasta para tras (medido no CI da
; v1.0.5, execucao #8).
; _python inteiro: e o interpretador que NOS entregamos, e o bytecode nasce
; em __pycache__ dentro de CADA pacote, nao so no topo de site-packages.
; models/ ganha arquivos de trava do huggingface ao carregar o modelo.
; Nada aqui e do cliente: projetos e configuracao moram na base dele.
Type: filesandordirs; Name: "{app}\_python"
Type: filesandordirs; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\backend\__pycache__"
Type: filesandordirs; Name: "{app}\motor\__pycache__"
Type: filesandordirs; Name: "{app}\_elementos\cache"
Type: filesandordirs; Name: "{app}\_uso"
Type: files; Name: "{app}\base.txt"

[Code]
const
  CLIENTE_WV2 = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

var
  AvisouSemWebView2: Boolean;

function Achou(Raiz: Integer; Chave: String): Boolean;
var
  V: String;
begin
  Result := RegQueryStringValue(Raiz, Chave, 'pv', V)
            and (V <> '') and (V <> '0.0.0.0');
end;

function TemWebView2(): Boolean;
begin
  { O EdgeUpdate e um componente de 32 bits: num Windows x64 ele registra em
    SOFTWARE\WOW6432Node\..., e nao em SOFTWARE\... Como este instalador roda
    em modo 64 bits, as funcoes de registro olham a visao de 64 por padrao e
    NAO ENCONTRAM o runtime que esta instalado.

    Medido em 09/10/2026: maquina com WebView2 151.0.4129.86 funcionando, e o
    instalador avisando ao cliente que nao havia WebView2 -- depois de tentar
    baixa-lo a toa. Mensagem errada e download desnecessario.

    Por isso as quatro combinacoes: as duas visoes do registro, e por maquina
    ou so para o usuario. }
  Result := Achou(HKLM32, CLIENTE_WV2) or Achou(HKLM64, CLIENTE_WV2)
            or Achou(HKCU32, CLIENTE_WV2) or Achou(HKCU64, CLIENTE_WV2);
end;

function TemInternet(): Boolean;
var
  Codigo: Integer;
begin
  { ping curto: so para saber se vale tentar o download }
  Result := Exec(ExpandConstant('{cmd}'), '/c ping -n 1 -w 2000 microsoft.com >nul 2>&1',
                 '', SW_HIDE, ewWaitUntilTerminated, Codigo) and (Codigo = 0);
end;

procedure InstalarWebView2();
var
  Destino: String;
  Codigo: Integer;
begin
  Destino := ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe');
  if not DownloadTemporaryFile('https://go.microsoft.com/fwlink/p/?LinkId=2124703',
                               'MicrosoftEdgeWebview2Setup.exe', '', nil) = 0 then
  begin
    { o download e opcional: se falhar, o app cai para o navegador }
  end;
  if FileExists(Destino) then
    Exec(Destino, '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  AvisouSemWebView2 := False;
  if TemWebView2() then
    Exit;

  { Em modo silencioso NAO se baixa nada. Instalacao silenciosa e o que o
    CI e um administrador de rede usam: ninguem esta olhando, e puxar
    130 MB sem aviso e abusar da maquina de outra pessoa. O app detecta a
    ausencia sozinho e abre no navegador. }
  if (not WizardSilent()) and TemInternet() then
  begin
    try
      InstalarWebView2();
    except
      { engolido de proposito: ver o aviso abaixo }
    end;
  end;

  if not TemWebView2() then
  begin
    { NAO abortar a instalacao. O editor funciona igual no navegador
      padrao; perder a janela propria e bem menos grave do que o cliente
      ficar sem o programa. O vox.pyw detecta isto sozinho e abre o
      navegador, explicando. }
    AvisouSemWebView2 := True;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { WizardSilent() e obrigatorio aqui. `/SUPPRESSMSGBOXES` silencia as
    caixas DO INNO, nao as que o [Code] abre: este MsgBox aparecia mesmo
    numa instalacao silenciosa.

    Duas consequencias, as duas medidas em 09/10/2026: no CI a esteira
    ficaria pendurada para sempre esperando um clique, e aqui quatro
    ciclos de teste empilharam quatro caixas na tela da usuaria. }
  if (CurStep = ssPostInstall) and AvisouSemWebView2
     and (not WizardSilent()) then
    MsgBox('O {#Nome} foi instalado.' + #13#10 + #13#10 +
           'Não foi possível preparar o componente de janela (WebView2) ' +
           'nesta máquina. Não tem problema: o editor vai abrir no seu ' +
           'navegador padrão e funciona exatamente igual.',
           mbInformation, MB_OK);
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;
