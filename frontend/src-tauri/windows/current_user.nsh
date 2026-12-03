!macro NSIS_HOOK_PREINSTALL
  ; Redirect only the default directory. An explicit /D path remains usable for tests.
  ${If} $INSTDIR == "$LOCALAPPDATA\${PRODUCTNAME}"
    StrCpy $INSTDIR "$LOCALAPPDATA\Programs\${PRODUCTNAME}"
    SetOutPath "$INSTDIR"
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
  !insertmacro StreamShortcutIcon "$DESKTOP\${PRODUCTNAME}.lnk"
  !insertmacro StreamShortcutIcon "$SMPROGRAMS\${PRODUCTNAME}.lnk"
  ${If} $AppStartMenuFolder != ""
    !insertmacro StreamShortcutIcon "$SMPROGRAMS\$AppStartMenuFolder\${PRODUCTNAME}.lnk"
  ${EndIf}
!macroend
