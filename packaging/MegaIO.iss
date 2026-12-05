; Installer für MegaIO (Inno Setup 6). Gebaut wird über packaging\build.ps1.
; Die AppId darf sich NIE ändern: Nur daran erkennt Windows eine neue Version als Update.

#ifndef AppVersion
  #error AppVersion fehlt. Bitte packaging\build.ps1 verwenden.
#endif

#define AppGuid "50372C6E-AA65-46E1-80CE-D39CC451622F"
#define AppUrl "https://github.com/schmackx/DesktopArduinoSteuerung"

[Setup]
AppId={{{#AppGuid}}
AppName=MegaIO
AppVersion={#AppVersion}
AppVerName=MegaIO {#AppVersion}
AppPublisher=schmackx
AppPublisherURL={#AppUrl}
AppUpdatesURL={#AppUrl}/releases
VersionInfoVersion={#AppVersion}
; Installation nur für den angemeldeten Benutzer, ohne Admin-Rechte
PrivilegesRequired=lowest
DefaultDirName={autopf}\MegaIO
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; Läuft die App noch, bittet das Setup darum, sie zu schließen (so wird sauber SAFE gesendet)
AppMutex=MegaIOAppMutex
CloseApplications=no
OutputDir=..\dist\installer
OutputBaseFilename=MegaIO-Setup-{#AppVersion}
SetupIconFile=..\build\MegaIO.ico
UninstallDisplayIcon={app}\MegaIO.exe
UninstallDisplayName=MegaIO
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Dateien der alten Version entfernen, damit beim Update nichts Veraltetes liegen bleibt.
; Die Einstellungen liegen woanders (%LOCALAPPDATA%\MegaIO\MegaIO) und bleiben erhalten.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\MegaIO\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\firmware\MegaIO\MegaIO.ino"; DestDir: "{app}\firmware\MegaIO"; Flags: ignoreversion
Source: "..\firmware\MegaIO\megaio_treiber.h"; DestDir: "{app}\firmware\MegaIO"; Flags: ignoreversion
Source: "..\examples\*"; DestDir: "{app}\examples"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; DestName: "LIESMICH.md"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\MegaIO"; Filename: "{app}\MegaIO.exe"
Name: "{autoprograms}\MegaIO Firmware (Arduino)"; Filename: "{app}\firmware\MegaIO"
Name: "{autodesktop}\MegaIO"; Filename: "{app}\MegaIO.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MegaIO.exe"; Description: "{cm:LaunchProgram,MegaIO}"; Flags: nowait postinstall skipifsilent

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{' + '{#AppGuid}' + '}_is1';

var
  OldVersion: String;

function InitializeSetup: Boolean;
begin
  if not RegQueryStringValue(HKCU, UninstallKey, 'DisplayVersion', OldVersion) then
    OldVersion := '';
  Result := True;
end;

{ Beim Update nichts noch einmal fragen: Ordner und Verknüpfungen bleiben wie gehabt }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (OldVersion <> '') and ((PageID = wpSelectDir) or (PageID = wpSelectTasks));
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (OldVersion <> '') and (CurPageID = wpReady) then
  begin
    WizardForm.PageNameLabel.Caption := 'Bereit zum Aktualisieren';
    WizardForm.PageDescriptionLabel.Caption :=
      'MegaIO ' + OldVersion + ' wird auf Version {#AppVersion} aktualisiert. Deine Einstellungen bleiben erhalten.';
    WizardForm.ReadyLabel.Caption := 'Klicke auf "Aktualisieren", um fortzufahren.';
    WizardForm.ReadyMemo.Visible := False;
    WizardForm.NextButton.Caption := '&Aktualisieren';
  end;
end;
