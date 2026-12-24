[Setup]
AppId=HDRpushCommunity
AppName=HDRpush Community
AppVersion={#AppVersion}
AppPublisher=Andrea Vivoda
AppPublisherURL=https://github.com/vivo1970/hdrpush-community
DefaultDirName={localappdata}\Programs\HDRpush Community
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
DisableProgramGroupPage=yes
OutputDir=..\release
OutputBaseFilename=HDRpush-Community-{#AppVersion}-Setup
Compression=zip
UninstallDisplayIcon={app}\HDRpush Community.exe
CloseApplications=no

[Files]
Source: "..\release\HDRpush-Community-{#AppVersion}.exe"; DestDir: "{app}"; DestName: "HDRpush Community.exe"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"
Source: "..\LICENSE-NOTICE.md"; DestDir: "{app}"
Source: "INSTALL.txt"; DestDir: "{app}"

[Icons]
Name: "{userprograms}\HDRpush Community"; Filename: "{app}\HDRpush Community.exe"
