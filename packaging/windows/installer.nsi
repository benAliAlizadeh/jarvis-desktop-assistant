; Input defines are provided by tools.build_windows. No network or elevation.
!if /FileExists "${NSISDIR}\Stubs\zlib_solid-amd64-unicode"
  Target amd64-unicode
!endif
Unicode true
RequestExecutionLevel user
SetCompressor /SOLID zlib
!include "MUI2.nsh"
!include "x64.nsh"

!define PRODUCT "Jarvis Desktop Assistant ${VERSION}"
!define APPDIR "$LOCALAPPDATA\Programs\JarvisDesktop\${VERSION}"
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\JarvisDesktop-${VERSION}"
!define SIGNIN "Software\Microsoft\Windows\CurrentVersion\Run"
!define LINK "$SMPROGRAMS\Jarvis ${VERSION}.lnk"
Name "${PRODUCT}"
OutFile "${OUTPUT}"
InstallDir "${APPDIR}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Jarvis Desktop Assistant"
VIAddVersionKey "FileDescription" "Jarvis per-user setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "See docs\THIRD_PARTY.md for dependency notices"
!define MUI_ICON "jarvis.ico"
!define MUI_UNICON "jarvis.ico"
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Farsi"

LangString Busy ${LANG_ENGLISH} "Close Jarvis from the tray and finish any other setup first."
LangString Busy ${LANG_FARSI} "ابتدا جارویس را از کنار ساعت ببند و منتظر پایان نصب دیگر بمان."
LangString Exists ${LANG_ENGLISH} "This version or its folder already exists. Uninstall this version first and check the folder."
LangString Exists ${LANG_FARSI} "این نسخه یا پوشه‌اش موجود است. ابتدا همین نسخه را حذف و پوشه را بررسی کن."

!macro Acquire
  SetShellVarContext current
  ${If} ${RunningX64}
    SetRegView 64
  ${Else}
    MessageBox MB_ICONSTOP "Windows x64 required." /SD IDOK
    SetErrorLevel 64
    Abort
  ${EndIf}
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\JarvisDesktop.Install") p .r0 ?e'
  Pop $1
  StrCmp $0 0 occupied
  StrCmp $1 183 occupied
  System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "Local\JarvisDesktop.Package") p .r2'
  StrCmp $2 0 free
  occupied:
    MessageBox MB_ICONSTOP "$(Busy)" /SD IDOK
    SetErrorLevel 73
    Abort
  free:
!macroend

Function .onInit
  IfSilent ready
    !insertmacro MUI_LANGDLL_DISPLAY
  ready:
  !insertmacro Acquire
  StrCpy $INSTDIR "${APPDIR}"
  IfFileExists "$INSTDIR\*.*" conflict
  IfFileExists "${LINK}" conflict
  ReadRegStr $3 HKCU "${REGKEY}" "InstallLocation"
  StrCmp $3 "" done
  conflict:
    MessageBox MB_ICONSTOP "$(Exists)$\r$\n$INSTDIR" /SD IDOK
    SetErrorLevel 80
    Abort
  done:
FunctionEnd

Function un.onInit
  !insertmacro Acquire
  ReadRegStr $3 HKCU "${REGKEY}" "InstallLocation"
  StrCmp $3 "${APPDIR}" 0 invalid
  StrCmp $INSTDIR $3 valid
  invalid:
    SetErrorLevel 81
    Abort
  valid:
  ReadRegDWORD $LANGUAGE HKCU "${REGKEY}" "Language"
FunctionEnd

Section "Jarvis"
  SetOutPath "$INSTDIR"
  SetOverwrite off
  ClearErrors
  File /r "${PAYLOAD}\*"
  IfErrors fail
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "${LINK}" "$INSTDIR\Jarvis.exe"
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\Jarvis.exe"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${REGKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${REGKEY}" "Language" $LANGUAGE
  WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
  IfErrors fail
  SetErrorLevel 0
  Goto done
  fail:
    DeleteRegKey HKCU "${REGKEY}"
    Delete "${LINK}"
    Delete "$INSTDIR\Uninstall.exe"
    SetOutPath "$TEMP"
    !include "owned.nsh"
    RMDir "$INSTDIR"
    SetErrorLevel 82
    Abort
  done:
SectionEnd

Section "Uninstall"
  SetOutPath "$TEMP"
  StrCpy $9 0
  !include "owned.nsh"
  StrCmp $9 1 failed
  ReadRegStr $0 HKCU "${SIGNIN}" "JarvisDesktop"
  StrCmp $0 '"$INSTDIR\Jarvis.exe"' 0 +2
  DeleteRegValue HKCU "${SIGNIN}" "JarvisDesktop"
  Delete "${LINK}"
  DeleteRegKey HKCU "${REGKEY}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  RMDir "$LOCALAPPDATA\Programs\JarvisDesktop"
  SetErrorLevel 0
  Goto done
  failed:
    MessageBox MB_ICONSTOP "$(Busy)" /SD IDOK
    SetErrorLevel 83
    Abort
  done:
SectionEnd
