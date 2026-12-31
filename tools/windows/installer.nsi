; Puts NeuroLab on a Windows computer, for one person, without the rights of an administrator.
; build.py starts this with VERSION, NUMBERS, APP (the folder to pack) and OUT (the file to write).

Unicode true
SetCompressor /SOLID lzma
SetCompressorDictSize 64
!include MUI2.nsh
!include FileFunc.nsh

!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\NeuroLab"

Name "NeuroLab"
OutFile "${OUT}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\NeuroLab"
InstallDirRegKey HKCU "${KEY}" "InstallLocation"
BrandingText "NeuroLab ${VERSION}"
VIProductVersion "${NUMBERS}"
VIAddVersionKey "ProductName" "NeuroLab"
VIAddVersionKey "FileDescription" "NeuroLab Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "MIT licence"

!define MUI_ICON "neurolab.ico"
!define MUI_UNICON "neurolab.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\NeuroLab.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open NeuroLab"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; A file that is in use cannot be replaced.
!macro CLOSED
  again:
    ClearErrors
    IfFileExists "$INSTDIR\python\python.exe" 0 free
    Rename "$INSTDIR\python\python.exe" "$INSTDIR\python\python.old"
    IfErrors 0 back
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "NeuroLab is open. Close its window, wait two minutes, and try again." /SD IDCANCEL IDRETRY again
    SetErrorLevel 2
    Quit
  back:
    Rename "$INSTDIR\python\python.old" "$INSTDIR\python\python.exe"
  free:
!macroend

; Only what the installer made. The folder could hold something else.
!macro CLEAN
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\licences"
  RMDir /r "$INSTDIR\bin"
  Delete "$INSTDIR\NeuroLab.exe"
  Delete "$INSTDIR\neurolab.ico"
  Delete "$INSTDIR\path.py"
!macroend

Section
  !insertmacro CLOSED
  !insertmacro CLEAN
  SetOutPath "$INSTDIR"
  File /r "${APP}\*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\NeuroLab.lnk" "$INSTDIR\NeuroLab.exe" "" "$INSTDIR\neurolab.ico"
  nsExec::Exec '"$INSTDIR\python\python.exe" -I "$INSTDIR\path.py" add "$INSTDIR\bin"'
  Pop $0
  WriteRegStr HKCU "${KEY}" "DisplayName" "NeuroLab"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\neurolab.ico"
  WriteRegStr HKCU "${KEY}" "URLInfoAbout" "https://github.com/amirhaghani-brain/neuro-lab"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" $0
SectionEnd

; Your projects, your settings and the packages that you added stay.
Section Uninstall
  !insertmacro CLOSED
  nsExec::Exec '"$INSTDIR\python\python.exe" -I "$INSTDIR\path.py" remove "$INSTDIR\bin"'
  Pop $0
  Delete "$SMPROGRAMS\NeuroLab.lnk"
  !insertmacro CLEAN
  RMDir /r "$LOCALAPPDATA\NeuroLab\window"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${KEY}"
SectionEnd
