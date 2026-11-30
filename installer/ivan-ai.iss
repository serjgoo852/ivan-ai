#define MyAppName "Иван AI"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "Ivan AI"

[Setup]
AppId={{A6D85B4A-8A64-4F70-9A25-4B42E12A7C31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\IvanAI
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
OutputDir=..\dist\installer
OutputBaseFilename=IvanAI-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#MyAppName}
SetupLogging=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
russian.CreateDesktopIcon=Создать ярлык на рабочем столе
english.CreateDesktopIcon=Create a desktop shortcut
russian.AdditionalTasks=Дополнительные параметры:
english.AdditionalTasks=Additional options:

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalTasks}"; Flags: unchecked

[Files]
Source: "..\dist\IvanAI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Иван AI"; Filename: "{app}\IvanAI.exe"
Name: "{autodesktop}\Иван AI"; Filename: "{app}\IvanAI.exe"; Tasks: desktopicon

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  LocalePath: String;
  LocaleCode: String;
begin
  if CurStep = ssPostInstall then
  begin
    LocalePath := ExpandConstant('{localappdata}\IvanAI\ui-locale.json');
    if not FileExists(LocalePath) then
    begin
      ForceDirectories(ExtractFileDir(LocalePath));
      if ActiveLanguage = 'english' then
        LocaleCode := 'en'
      else
        LocaleCode := 'ru';
      SaveStringToFile(LocalePath, '{"locale":"' + LocaleCode + '"}', False);
    end;
  end;
end;
