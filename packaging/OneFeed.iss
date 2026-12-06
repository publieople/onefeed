; OneFeed 的 Windows 安装包（Inno Setup 6）。
; 构建：scripts/build_windows.py 会先跑 PyInstaller，再调 ISCC 编译这个脚本。
; 版本由命令行 /DAppVersion=x.y.z 传入。

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1F2E52-8E2B-4C4E-9E4E-OneFeed000001}
AppName=OneFeed
AppVersion={#AppVersion}
AppPublisher=OneFeed
DefaultDirName={localappdata}\Programs\OneFeed
DefaultGroupName=OneFeed
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=OneFeed-Setup-{#AppVersion}-win64
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\OneFeed.exe
SetupLogging=yes

[Languages]
Name: "zh"; MessagesFile: "languages\ChineseSimplified.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务:"; Flags: unchecked

[Files]
Source: "..\dist\OneFeed\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\OneFeed"; Filename: "{app}\OneFeed.exe"
Name: "{autodesktop}\OneFeed"; Filename: "{app}\OneFeed.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\OneFeed.exe"; Description: "启动 OneFeed"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"