; Inno Setup script: the Windows installer.
;
; It packages the PyInstaller one-folder build, so build that first:
;
;   pyinstaller --clean --noconfirm packaging/evans.spec
;   iscc packaging\evans.iss
;
; which writes dist\Evans-Setup-<version>.exe. Inno Setup 6.3 or newer.
;
; Per user, no admin rights: it installs into %LOCALAPPDATA%\Programs\Evans
; and writes only to the current user's registry. A student on a locked-down
; university machine can install it, and nothing asks for elevation.

; The version comes from the package, the one place it is written down, so
; the installer cannot drift from what `evans --version` prints. Read at
; compile time: the first line of src\evans\__init__.py that starts with
; `__version__`, and whatever sits between its quotes.
#define VersionFile AddBackslash(SourcePath) + "..\src\evans\__init__.py"
#define AppVersion ""
#define FileHandle
#define FileLine
#define Quoted

#sub ReadVersionLine
  #expr FileLine = FileRead(FileHandle)
  #if Pos("__version__", FileLine) == 1
    #expr Quoted = Copy(FileLine, Pos('"', FileLine) + 1)
    #expr AppVersion = Copy(Quoted, 1, Pos('"', Quoted) - 1)
  #endif
#endsub

#expr FileHandle = FileOpen(VersionFile)
#if !FileHandle
  #error Cannot open the version file
#endif
#for {0; !FileEof(FileHandle) && AppVersion == ""; 0} ReadVersionLine
#expr FileClose(FileHandle)
#if AppVersion == ""
  #error No __version__ line in src\evans\__init__.py
#endif

; The taskbar identity src\evans\app.py claims at start-up. The shortcuts
; carry the same one, so a pinned shortcut and the running window are one
; taskbar button rather than two.
#define AppUserModelID "LeonGorecki.Evans"
#define ProgId "Evans.Model"
#define ProjectProgId "Evans.Project"

[Setup]
; Never change this: it is how a newer installer recognises an older install
; and upgrades it in place instead of installing a second copy beside it.
AppId={{1AEA92A7-EBDD-44A5-8F6E-06CA605C78F8}
AppName=Evans
AppVersion={#AppVersion}
AppVerName=Evans {#AppVersion}
AppPublisher=Leon Gorecki
AppPublisherURL=https://github.com/leo-01000111/evans
AppSupportURL=https://github.com/leo-01000111/evans/issues
AppUpdatesURL=https://github.com/leo-01000111/evans/releases
AppCopyright=Copyright (c) Leon Gorecki. GNU GPL v3 or later.
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Evans

PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Evans
DefaultGroupName=Evans
DisableProgramGroupPage=yes
; An upgrade goes where the first install went, without asking again.
DisableDirPage=auto
UsePreviousAppDir=yes

; The PyInstaller build is 64-bit.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

SourceDir=..
OutputDir=dist
OutputBaseFilename=Evans-Setup-{#AppVersion}
SetupIconFile=src\evans\ui\icons\app.ico
UninstallDisplayIcon={app}\Evans.exe
UninstallDisplayName=Evans
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

; Close a running Evans before replacing its files, and the shell is told
; about the .evx, .fmdl and .evproj associations so Explorer picks up the icon
; straight away.
CloseApplications=yes
RestartApplications=no
ChangesAssociations=yes

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: modelassoc; Description: "Open Evans models and projects (.evx, .fmdl, .evproj) with Evans"; \
    GroupDescription: "File associations:"

[InstallDelete]
; PyInstaller's bundle changes shape between versions: a DLL one release
; needed is gone in the next. Clear the old bundle on upgrade so stale files
; cannot be loaded beside the new ones. Program files only — the user's
; settings live in the registry under Software\Evans and are never touched.
Type: filesandordirs; Name: "{app}\_internal"

[UninstallDelete]
; What Evans' updater downloaded and did not get to delete.
Type: filesandordirs; Name: "{%TEMP}\Evans-update"

[Files]
Source: "dist\Evans\*"; DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Evans"; Filename: "{app}\Evans.exe"; \
    AppUserModelID: "{#AppUserModelID}"; Comment: "Classical and modern control workbench"
Name: "{autodesktop}\Evans"; Filename: "{app}\Evans.exe"; \
    AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Registry]
; .evx is Evans' own format (.fmdl its older name), and .evproj its project
; file, so Evans may be their default program. Not .m or .mlx: those belong to MATLAB, and an installer
; that took them over would be rude to anybody who has both.
;
; HKA is HKCU in a per-user install. Uninstall removes exactly these keys
; and values; the settings under Software\Evans stay where they are.
Root: HKA; Subkey: "Software\Classes\.evx"; ValueType: string; ValueName: ""; \
    ValueData: "{#ProgId}"; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\.evx\OpenWithProgids"; ValueType: string; \
    ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\.fmdl"; ValueType: string; ValueName: ""; \
    ValueData: "{#ProgId}"; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\.fmdl\OpenWithProgids"; ValueType: string; \
    ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueName: ""; \
    ValueData: "Evans model"; Flags: uninsdeletekey; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; \
    ValueName: "AppUserModelID"; ValueData: "{#AppUserModelID}"; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; \
    ValueName: ""; ValueData: "{app}\Evans.exe,0"; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; \
    ValueName: ""; ValueData: """{app}\Evans.exe"" ""%1"""; Tasks: modelassoc
; A project file (Phase 8, R7): its own type, so Explorer says "Evans project".
Root: HKA; Subkey: "Software\Classes\.evproj"; ValueType: string; ValueName: ""; \
    ValueData: "{#ProjectProgId}"; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\.evproj\OpenWithProgids"; ValueType: string; \
    ValueName: "{#ProjectProgId}"; ValueData: ""; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\{#ProjectProgId}"; ValueType: string; ValueName: ""; \
    ValueData: "Evans project"; Flags: uninsdeletekey; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\{#ProjectProgId}"; ValueType: string; \
    ValueName: "AppUserModelID"; ValueData: "{#AppUserModelID}"; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\{#ProjectProgId}\DefaultIcon"; ValueType: string; \
    ValueName: ""; ValueData: "{app}\Evans.exe,0"; Tasks: modelassoc
Root: HKA; Subkey: "Software\Classes\{#ProjectProgId}\shell\open\command"; ValueType: string; \
    ValueName: ""; ValueData: """{app}\Evans.exe"" ""%1"""; Tasks: modelassoc
; Lists Evans under "Open with" for .evx, .fmdl and .evproj, with its proper name.
Root: HKA; Subkey: "Software\Classes\Applications\Evans.exe"; ValueType: string; \
    ValueName: "FriendlyAppName"; ValueData: "Evans"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\Evans.exe\SupportedTypes"; \
    ValueType: string; ValueName: ".evx"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\Evans.exe\SupportedTypes"; \
    ValueType: string; ValueName: ".fmdl"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\Evans.exe\SupportedTypes"; \
    ValueType: string; ValueName: ".evproj"; ValueData: ""

[Run]
Filename: "{app}\Evans.exe"; Description: "{cm:LaunchProgram,Evans}"; \
    Flags: nowait postinstall skipifsilent
; Evans' own updater (src\evans\ui\updater.py) runs this installer silently.
; "Update now" passes /relaunch=1 to get Evans back once the files are in;
; "Update when I close Evans" does not, since the user has just closed it.
Filename: "{app}\Evans.exe"; Flags: nowait; Check: RelaunchRequested

[Code]
function RelaunchRequested: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;
