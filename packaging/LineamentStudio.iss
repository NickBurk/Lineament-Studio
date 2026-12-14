#ifndef BundleDirectory
  #error BundleDirectory must point to a verified extracted portable tree
#endif
#ifndef InstallerDirectory
  #error InstallerDirectory must be provided
#endif
#ifndef BundleVersion
  #error BundleVersion must be provided
#endif

[Setup]
AppId={{F578C02D-B53F-4F64-81BA-2C9B4824DC9E}
AppName=Lineament Studio
AppVersion={#BundleVersion}
AppPublisher=Lineament Studio
DefaultDirName={localappdata}\Programs\Lineament Studio
DefaultGroupName=Lineament Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
OutputDir={#InstallerDirectory}
OutputBaseFilename=LineamentStudio-Windows-x64-Setup-development
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\LineamentStudio.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "{#BundleDirectory}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Lineament Studio"; Filename: "{app}\LineamentStudio.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Lineament Studio"; Filename: "{app}\LineamentStudio.exe"; WorkingDir: "{app}"; Tasks: desktopicon
