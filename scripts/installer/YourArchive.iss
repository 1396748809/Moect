; Build with scripts/installer/build.ps1 after python scripts/build.py.
#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif

[Setup]
AppId={{7BD858AA-F92D-42B1-8460-78BE91A66316}
AppName=YourArchive
AppVersion={#AppVersion}
AppPublisher=Bruee Lab
AppPublisherURL=https://github.com/bruee-lab/YourArchive
AppSupportURL=https://github.com/bruee-lab/YourArchive/issues
AppUpdatesURL=https://github.com/bruee-lab/YourArchive/releases
DefaultDirName={code:GetDefaultDir}
DefaultGroupName=YourArchive
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputBaseFilename=YourArchive-{#AppVersion}-Setup-x64
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\YourArchive.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
WizardSizePercent=110
DisableWelcomePage=yes
DisableDirPage=no
DisableProgramGroupPage=yes
DisableReadyPage=no
DisableStartupPrompt=yes
ShowLanguageDialog=no
UsePreviousAppDir=yes
CloseApplications=yes
CloseApplicationsFilter=YourArchive.exe,YourArchiveMCP.exe
RestartApplications=no
SetupMutex=YourArchiveInstaller-7BD858AA-F92D-42B1-8460-78BE91A66316
VersionInfoVersion={#AppVersion}
VersionInfoProductName=YourArchive
VersionInfoDescription=YourArchive 安装程序

[Languages]
Name: "chinesesimp"; MessagesFile: "ChineseSimplified.isl"

[Messages]
WindowsVersionNotSupported=YourArchive 当前桌面版需要 Windows 10 1809（64 位）或更新版本。Windows 7/8 无法运行随附的 Python 3.11 和现代 WebView2，安装兼容模式或更换安装位置无法解决此问题。请在 Windows 10/11 导出后，将完整 HTML 归档复制到旧电脑阅读。
ReadyLabel1=点击“安装”，即可在这台电脑上使用 YourArchive。
ReadyLabel2a=将为当前用户安装软件，并创建开始菜单入口。桌面快捷方式按您的选择创建。已有的配置、聊天快照和导出记录会保留。
FinishedLabel=YourArchive 已安装完成。

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式："

[Files]
Source: "..\..\dist\YourArchive\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\build-support\MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy

[InstallDelete]
Type: files; Name: "{app}\修复说明.md"
; Obsolete pywebview HTTPS dependency shipped in 1.4.1.
Type: files; Name: "{app}\_internal\cryptography\hazmat\bindings\_rust.pyd"; Check: FileExists(ExpandConstant('{app}\Moect.exe'))

[Icons]
Name: "{userdesktop}\YourArchive"; Filename: "{app}\YourArchive.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{userprograms}\YourArchive"; Filename: "{app}\YourArchive.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\YourArchive.exe"; Description: "启动 YourArchive"; Flags: nowait postinstall skipifsilent

[Code]
const
  DRIVE_FIXED = 3;

function GetDriveType(lpRootPathName: String): UINT;
  external 'GetDriveTypeW@kernel32.dll stdcall';

// Prefer a fixed disk that is not the system drive, so the program and its
// caches do not fill C:. Machines with only C: keep the per-user default.
function CanWrite(Root: String): Boolean;
var
  Probe: String;
begin
  Probe := Root + '.install-probe';
  Result := SaveStringToFile(Probe, 'probe', False);
  if Result then
    DeleteFile(Probe);
end;

function GetDefaultDir(Param: String): String;
var
  Code: Integer;
  Root: String;
begin
  for Code := Ord('D') to Ord('F') do
  begin
    Root := Chr(Code) + ':\';
    if (GetDriveType(Root) = DRIVE_FIXED) and CanWrite(Root) then
    begin
      Result := Root + 'YourArchive';
      Exit;
    end;
  end;
  Result := ExpandConstant('{localappdata}\Programs\YourArchive');
end;

function RuntimeIn(Root: Integer): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Root,
    'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
    'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

function HasWebView2: Boolean;
begin
  Result := RuntimeIn(HKCU) or RuntimeIn(HKLM32) or RuntimeIn(HKLM64);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExitCode: Integer;
begin
  Result := '';
  if HasWebView2 then Exit;
  WizardForm.StatusLabel.Caption := '正在准备 Microsoft Edge WebView2 运行环境…';
  ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
  if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'),
      '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, ExitCode) then
    Result := '无法启动 WebView2 安装程序。请安装 Microsoft Edge WebView2 Runtime 后重试。'
  else if not HasWebView2 then
    Result := 'WebView2 尚未安装成功。首次安装此运行环境需要联网，请检查网络后重试。';
end;
