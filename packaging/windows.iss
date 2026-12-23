; Windows installer, built by .github/workflows/release.yml with Inno Setup.
; Installs for one person, so it needs no administrator password.
#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6E0D8C52-8C1B-4C55-9C0E-7B0F1B5E2A31}
AppName=NHS Board Radar
AppVersion={#Version}
AppPublisher=NHS Board Radar (independent project)
AppPublisherURL=https://github.com/HazzJC/nhs-board-radar
; a short path: Windows limits how long a file's full path can be
DefaultDirName={localappdata}\NHSBoardRadar
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
DisableDirPage=yes
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=NHS-Board-Radar-Windows-Setup
SetupIconFile=radar.ico
UninstallDisplayIcon={app}\radar.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Messages]
WelcomeLabel2=This installs NHS Board Radar on your computer, for you only.%n%nThe first time you open it, it downloads the parts it needs (about 1 GB). That takes a few minutes and needs an internet connection.
FinishedLabel=NHS Board Radar is installed. Open it from the desktop or the Start menu.%n%nThe first time takes a few minutes: a window of scrolling text appears, then your web browser opens.

[Files]
Source: "..\build\windows\*"; DestDir: "{app}"; Excludes: "\config\organisations.csv,\config\sources.yaml"; Flags: recursesubdirs ignoreversion
; changed from the dashboard, so an update leaves them alone
Source: "..\build\windows\config\organisations.csv"; DestDir: "{app}\config"; Flags: onlyifdoesntexist
Source: "..\build\windows\config\sources.yaml"; DestDir: "{app}\config"; Flags: onlyifdoesntexist
Source: "radar.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\NHS Board Radar"; Filename: "{app}\Start NHS Board Radar.bat"; WorkingDir: "{app}"; IconFilename: "{app}\radar.ico"
Name: "{autoprograms}\NHS Board Radar\NHS Board Radar"; Filename: "{app}\Start NHS Board Radar.bat"; WorkingDir: "{app}"; IconFilename: "{app}\radar.ico"
Name: "{autoprograms}\NHS Board Radar\Papers and settings folder"; Filename: "{app}"
Name: "{autoprograms}\NHS Board Radar\Repair NHS Board Radar"; Filename: "{app}\Set up NHS Board Radar.bat"; WorkingDir: "{app}"

[Run]
Filename: "{app}\Start NHS Board Radar.bat"; WorkingDir: "{app}"; Description: "Open NHS Board Radar now"; Flags: postinstall shellexec nowait skipifsilent

[UninstallDelete]
; the downloaded libraries go; data\ and private\ (collected papers and your topics) stay
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\src"
