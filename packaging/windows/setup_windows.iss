; Inno Setup script for the Windows installer of Mixsmith (standard package; the program downloads the AI separation when it is ticked here, or later).
; Build:  python build.py setup   (PyInstaller onedir into dist_setup, then ISCC with this script)
; Wizard pictures in Kieselwerk style: python packaging/windows/make_wizard_images.py

#define AppName "Mixsmith"
#ifndef AppVersion
  #define AppVersion "1.2.4"
#endif
#define AppPublisher "Kieselwerk"
#define AppExe "Mixsmith.exe"
#define Root "..\.."

[Setup]
AppId={{806DC58E-2B7C-47B7-9048-6541CD1B72AD}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL=https://kieselwerk.com
AppContact=info@kieselwerk.com
AppComments=Mischen und Mastern nach Referenzsongs. Kieselwerk, Kay Seufferheld, Augsburg.
AppSupportURL=https://github.com/Kieselwerk/Mixsmith/issues
AppUpdatesURL=https://github.com/Kieselwerk/Mixsmith/releases/latest
AppCopyright=© 2026–2027 Kay Seufferheld, Kieselwerk, Augsburg
VersionInfoCompany=Kieselwerk – Kay Seufferheld, Augsburg
VersionInfoDescription=Mixsmith Setup – Mischen und Mastern nach Referenzsongs
VersionInfoVersion={#AppVersion}
VersionInfoTextVersion={#AppVersion}
VersionInfoProductName=Mixsmith
VersionInfoProductVersion={#AppVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoCopyright=© 2026–2027 Kay Seufferheld, Kieselwerk, Augsburg. GNU GPLv3.
VersionInfoOriginalFileName=Mixsmith-{#AppVersion}-Windows-Setup.exe
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
OutputDir={#Root}\installer
OutputBaseFilename=Mixsmith-{#AppVersion}-Windows-Setup
SetupIconFile={#Root}\logo.ico
LicenseFile={#Root}\LICENSE
WizardStyle=modern
WizardImageFile=wizard_164.bmp,wizard_205.bmp,wizard_246.bmp,wizard_328.bmp
WizardSmallImageFile=wizard_small_55.bmp,wizard_small_69.bmp,wizard_small_83.bmp,wizard_small_110.bmp
WizardImageStretch=no
WizardImageAlphaFormat=defined
WizardImageBackColor=$00706C25
WizardSmallImageBackColor=$00706C25
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ShowLanguageDialog=no
CloseApplications=yes

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Messages]
german.WelcomeLabel1=Willkommen bei Mixsmith
german.WelcomeLabel2=Mixsmith mischt und mastert eigene Songs nach dem Vorbild von Songs, deren Klang dir gefällt.%n%nDieser Assistent installiert [name/ver] auf deinem Computer. Mixsmith ist freie Software von Kieselwerk unter der GNU GPLv3.%n%nSchließe am besten alle anderen Programme, bevor du fortfährst.
german.FinishedHeadingLabel=Mixsmith ist installiert
german.FinishedLabel=Mixsmith ist jetzt auf deinem Computer. Du findest es im Startmenü.%n%nTipp: Unter „Tutorial ansehen“ zeigt dir Mixi in zweieinhalb Minuten die wichtigsten Funktionen.

[Tasks]
Name: "ki"; Description: "KI-Trennung nach der Installation laden (kostenlos, 0,3 GB, mit NVIDIA-Grafikkarte 3 GB)"; GroupDescription: "KI-Trennung (zerlegt Songs in einzelne Spuren, geht auch später im Programm):"
Name: "desktopicon"; Description: "Verknüpfung auf dem Desktop anlegen"; GroupDescription: "Zusätzliche Verknüpfungen:"

[InstallDelete]
; left over from an installation that was broken off. The old program files stay until the new ones are complete, see SwapIn
Type: filesandordirs; Name: "{app}\_internal.neu"
Type: files; Name: "{app}\models\*.ckpt"
Type: files; Name: "{app}\models\*.pth"

[Files]
; The program files are unpacked next to the old ones and take their place only when they are complete. Until then the old version
; can still be started; before, whoever clicked Mixsmith during an update got an error message. Mixsmith.exe therefore comes last.
Source: "{#Root}\dist_setup\Mixsmith\_internal\*"; DestDir: "{app}\_internal.neu"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Root}\dist_setup\Mixsmith\*"; Excludes: "\_internal,\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "{#Root}\profiles\*"; DestDir: "{app}\profiles"; Flags: ignoreversion recursesubdirs
Source: "{#Root}\logo.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\LIZENZEN.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\dist_setup\Mixsmith\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion; BeforeInstall: SwapIn

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; Comment: "Mischen und Mastern nach Referenzsongs"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Parameters: "--ai-setup"; Description: "Mixsmith jetzt starten und die KI-Trennung laden"; Flags: nowait postinstall skipifsilent; Tasks: ki
Filename: "{app}\{#AppExe}"; Description: "Mixsmith jetzt starten"; Flags: nowait postinstall skipifsilent; Tasks: not ki

; update from inside the program: start the new version again, without administrator rights
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser skipifnotsilent; Check: IsUpdate

[UninstallDelete]
; the AI separation and updates that the program downloaded; profiles, settings and models in %APPDATA%\Mixsmith stay
Type: filesandordirs; Name: "{localappdata}\Mixsmith\update"
Type: filesandordirs; Name: "{localappdata}\Mixsmith\ki"
Type: dirifempty; Name: "{localappdata}\Mixsmith"
; the program files were unpacked under another name, so the uninstaller does not know them
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\_internal.neu"
Type: filesandordirs; Name: "{app}\_internal.alt"
Type: dirifempty; Name: "{app}"

[Code]
{ Kieselwerk colours (TColor is $00BBGGRR): sand #EFEBE4, petrol #256C70, graphite #1F2422, light petrol #BFD3D2 }
const
  Sand = $00E4EBEF; Petrol = $00706C25; Graphit = $0022241F; PetrolHell = $00D2D3BF;

var
  Closed, Done: Boolean;

{ /UPDATE=<file>: started by Mixsmith itself. The file tells the program that it may close now; then wait until it is gone. }
function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|}') <> '';
end;

{ Nobody is running this program file? }
function IsFree(Exe: String): Boolean;
var
  S: TFileStream;
begin
  Result := True;
  if not FileExists(Exe) then Exit;
  try
    S := TFileStream.Create(Exe, fmOpenReadWrite or fmShareExclusive);
    S.Free;
  except
    Result := False;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  I: Integer; Exe: String;
begin
  Result := '';
  if not IsUpdate then Exit;
  SaveStringToFile(ExpandConstant('{param:UPDATE|}'), 'bereit', False);
  Exe := ExpandConstant('{app}\{#AppExe}');
  for I := 1 to 240 do begin
    Closed := IsFree(Exe);
    if Closed then Exit;
    Sleep(250);
  end;
  Result := 'Mixsmith ist noch geöffnet. Bitte schließe es und starte das Update noch einmal.';
end;

{ Ends Mixsmith if it was started again while the update was running. Only the copy in this folder. }
procedure StopProgram;
var
  R: Integer; Exe: String;
begin
  Exe := ExpandConstant('{app}\{#AppExe}');
  StringChangeEx(Exe, '''', '''''', True);
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), '-NoProfile -NonInteractive -Command "Get-Process | Where-Object { $_.Path -eq ''' + Exe + ''' } | Stop-Process -Force"', '', SW_HIDE, ewWaitUntilTerminated, R);
end;

{ The new program files are complete: put them in the place of the old ones. Mixsmith.exe follows right after this. }
procedure SwapIn;
var
  Dir, Exe: String; I: Integer;
begin
  Dir := ExpandConstant('{app}\_internal');
  Exe := ExpandConstant('{app}\{#AppExe}');
  if not DirExists(Dir + '.neu') then Exit;
  I := 0;
  repeat
    { Windows renames the folder of a running program without complaint, so look at Mixsmith.exe first }
    if IsFree(Exe) then begin
      DelTree(Dir + '.alt', True, True, True);
      if not DirExists(Dir) or RenameFile(Dir, Dir + '.alt') then begin
        if (not FileExists(Exe) or DeleteFile(Exe)) and RenameFile(Dir + '.neu', Dir) then Exit;
        if DirExists(Dir + '.alt') then RenameFile(Dir + '.alt', Dir);
      end;
    end;
    Sleep(250);
    I := I + 1;
    { still open: an update waits 20 seconds, then it ends the program; otherwise ask }
    if IsUpdate then begin
      if I mod 80 = 0 then StopProgram;
    end else if I mod 20 = 0 then
      if MsgBox('Mixsmith ist noch geöffnet. Bitte schließe es und klicke dann auf „Wiederholen“.', mbError, MB_RETRYCANCEL) = IDCANCEL then Abort;
  until I > 2400;
  RaiseException('Die neuen Programmdateien ließen sich nicht einsetzen. Bitte starte den Computer neu und dann dieses Setup noch einmal.');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    Done := True;
    DelTree(ExpandConstant('{app}\_internal.alt'), True, True, True);
  end;
end;

{ An update says what it does; the setup shows nothing but this page. }
procedure CurPageChanged(CurPageID: Integer);
begin
  if not IsUpdate then Exit;
  WizardForm.Caption := 'Mixsmith wird aktualisiert';
  WizardForm.PageNameLabel.Caption := 'Mixsmith wird aktualisiert';
  WizardForm.PageDescriptionLabel.Caption := 'Version {#AppVersion} wird installiert. Danach startet Mixsmith von selbst.';
end;

{ Broken off: the old version is still complete, so start it again. }
procedure DeinitializeSetup;
var
  R: Integer; Exe: String;
begin
  if Done or not Closed then Exit;
  Exe := ExpandConstant('{app}\{#AppExe}');
  if FileExists(Exe) then ExecAsOriginalUser(Exe, '', '', SW_SHOWNORMAL, ewNoWait, R);
end;

procedure InitializeWizard;
begin
  WizardForm.Color := Sand;
  WizardForm.MainPanel.Color := Petrol;
  WizardForm.PageNameLabel.Font.Color := Sand;
  WizardForm.PageNameLabel.Font.Name := 'Segoe UI Semibold';
  WizardForm.PageDescriptionLabel.Font.Color := PetrolHell;
  WizardForm.InnerPage.Color := Sand;
  WizardForm.WelcomePage.Color := Sand;
  WizardForm.FinishedPage.Color := Sand;
  WizardForm.WelcomeLabel1.Font.Color := Petrol;
  WizardForm.WelcomeLabel1.Font.Name := 'Segoe UI Semibold';
  WizardForm.WelcomeLabel2.Font.Color := Graphit;
  WizardForm.FinishedHeadingLabel.Font.Color := Petrol;
  WizardForm.FinishedHeadingLabel.Font.Name := 'Segoe UI Semibold';
  WizardForm.FinishedLabel.Font.Color := Graphit;
end;
