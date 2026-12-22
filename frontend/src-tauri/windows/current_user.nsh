!define STREAM_FIGMA_HELPER "resources\bridge\streamxr-figma-startup.exe"
!define STREAM_RUN_KEY "Software\Microsoft\Windows\CurrentVersion\Run"
!define STREAM_RUN_VALUE "StreamXR Figma Bridge"

!macro StreamStopFigmaWatcher
  ${If} $INSTDIR == "$LOCALAPPDATA\Programs\${PRODUCTNAME}"
  ${AndIf} ${FileExists} "$INSTDIR\${STREAM_FIGMA_HELPER}"
    ExecWait '"$INSTDIR\${STREAM_FIGMA_HELPER}" --stop' $0
    ${If} $0 != 0
      Abort "Не удалось завершить наблюдатель Figma для обновления."
    ${EndIf}
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  ; Redirect only the default directory. An explicit /D path remains usable for tests.
  ${If} $INSTDIR == "$LOCALAPPDATA\${PRODUCTNAME}"
    StrCpy $INSTDIR "$LOCALAPPDATA\Programs\${PRODUCTNAME}"
    SetOutPath "$INSTDIR"
  ${EndIf}
  !insertmacro StreamStopFigmaWatcher
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro StreamStopFigmaWatcher
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $UpdateMode <> 1
  ${AndIf} $INSTDIR == "$LOCALAPPDATA\Programs\${PRODUCTNAME}"
    ReadRegStr $0 HKCU "${STREAM_RUN_KEY}" "${STREAM_RUN_VALUE}"
    ${If} $0 == '"$INSTDIR\${STREAM_FIGMA_HELPER}"'
      DeleteRegValue HKCU "${STREAM_RUN_KEY}" "${STREAM_RUN_VALUE}"
    ${EndIf}
  ${EndIf}
!macroend

!macro StreamShortcutIcon LINK
  !insertmacro IsShortcutTarget "${LINK}" "$INSTDIR\${MAINBINARYNAME}.exe"
  Pop $0
  ${If} $0 = 1
    CreateShortcut "${LINK}" "$INSTDIR\${MAINBINARYNAME}.exe" "" "$INSTDIR\resources\brand\stream-mark.ico" 0
    !insertmacro SetLnkAppUserModelId "${LINK}"
    System::Call 'shell32::SHChangeNotify(i 0x2000, i 5, w "${LINK}", p 0)'
  ${EndIf}
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ${If} $INSTDIR == "$LOCALAPPDATA\Programs\${PRODUCTNAME}"
    ; Honour an existing opt-out. Start immediately for an already open Figma session.
    ClearErrors
    ReadRegDWORD $0 HKCU "Software\StreamXR\FigmaBridge" "Enabled"
    ${If} ${Errors}
      StrCpy $0 1
    ${EndIf}
    ${If} $0 == 1
      ReadRegStr $1 HKCU "${STREAM_RUN_KEY}" "${STREAM_RUN_VALUE}"
      ${If} $1 == ""
      ${OrIf} $1 == '"$INSTDIR\${STREAM_FIGMA_HELPER}"'
        WriteRegStr HKCU "${STREAM_RUN_KEY}" "${STREAM_RUN_VALUE}" '"$INSTDIR\${STREAM_FIGMA_HELPER}"'
        Exec '"$INSTDIR\${STREAM_FIGMA_HELPER}" --after-install'
      ${EndIf}
    ${EndIf}
  ${EndIf}
  !insertmacro StreamShortcutIcon "$DESKTOP\${PRODUCTNAME}.lnk"
  !insertmacro StreamShortcutIcon "$SMPROGRAMS\${PRODUCTNAME}.lnk"
  ${If} $AppStartMenuFolder != ""
    !insertmacro StreamShortcutIcon "$SMPROGRAMS\$AppStartMenuFolder\${PRODUCTNAME}.lnk"
  ${EndIf}
!macroend
