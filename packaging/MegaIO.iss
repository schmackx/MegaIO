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
; Aussehen: dunkel wie die App, eigene Bilder (packaging\make_wizard_images.py)
WizardStyle=modern dark windows11
DisableWelcomePage=no
WizardImageFile=..\build\wizard\large_100.png,..\build\wizard\large_150.png,..\build\wizard\large_200.png,..\build\wizard\large_250.png
WizardSmallImageFile=..\build\wizard\small_58.png,..\build\wizard\small_87.png,..\build\wizard\small_116.png,..\build\wizard\small_145.png

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Messages]
german.ClickNext=Mit "Weiter" geht es los, mit "Abbrechen" beendest du das Setup.
german.SelectDirDesc=Wohin soll MegaIO installiert werden?
german.SelectDirLabel3=MegaIO wird in diesen Ordner installiert.
german.SelectDirBrowseLabel=Klicke auf "Weiter". Für einen anderen Ordner klicke auf "Durchsuchen".
german.SelectTasksDesc=Was soll zusätzlich eingerichtet werden?
german.SelectTasksLabel2=Wähle aus, was du möchtest, und klicke dann auf "Weiter".
german.ReadyLabel1=Alles ist vorbereitet.
german.ReadyLabel2a=Klicke auf "Installieren", um zu beginnen, oder auf "Zurück", um etwas zu ändern.
german.ReadyLabel2b=Klicke auf "Installieren", um zu beginnen.
german.InstallingLabel=Einen Moment, MegaIO wird installiert.
german.ClickFinish=Klicke auf "Fertigstellen", um das Setup zu beenden.
german.WelcomeLabel1=Willkommen bei MegaIO
german.WelcomeLabel2=Version {#AppVersion} wird auf deinem PC eingerichtet.%n%nSchalte, dimme und überwache deinen Arduino Mega 2560, Uno oder Nano – mit Kacheln, Logik und Timern, ganz ohne Programmieren.%n%nAdmin-Rechte brauchst du nicht.
german.FinishedHeadingLabel=MegaIO ist bereit
german.FinishedLabel=Stecke den Arduino an, starte MegaIO und spiele einmal die Firmware auf (Einstellungen → Firmware aufspielen). Die Anleitung findest du im Startmenü.
german.FinishedLabelNoIcons=Stecke den Arduino an, starte MegaIO und spiele einmal die Firmware auf (Einstellungen → Firmware aufspielen).

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Dateien der alten Version entfernen, damit beim Update nichts Veraltetes liegen bleibt.
; Die Einstellungen liegen woanders (%LOCALAPPDATA%\MegaIO\MegaIO) und bleiben erhalten.
Type: filesandordirs; Name: "{app}\_internal"
; bis 1.7.0 lag hier die README als Anleitung
Type: files; Name: "{app}\LIESMICH.md"

[Files]
Source: "..\dist\MegaIO\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\firmware\MegaIO\MegaIO.ino"; DestDir: "{app}\firmware\MegaIO"; Flags: ignoreversion
Source: "..\firmware\MegaIO\megaio_treiber.h"; DestDir: "{app}\firmware\MegaIO"; Flags: ignoreversion
Source: "..\examples\*"; DestDir: "{app}\examples"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\installer\MegaIO-Anleitung-{#AppVersion}.pdf"; DestDir: "{app}"; DestName: "MegaIO-Anleitung.pdf"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\THIRD_PARTY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\MegaIO"; Filename: "{app}\MegaIO.exe"
Name: "{autoprograms}\MegaIO Anleitung"; Filename: "{app}\MegaIO-Anleitung.pdf"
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
