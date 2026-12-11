; SPDX-License-Identifier: GPL-3.0-or-later
; Instalador por usuário (sem senha de administrador). Gerado por construir.py.
Unicode true
!include "MUI2.nsh"

!define NOME "ArchBIM"
!define CHAVE "Software\Microsoft\Windows\CurrentVersion\Uninstall\ArchBIM"

Name "${NOME} ${VERSAO}"
OutFile "${SAIDA}"
; pasta fixa, sem página de escolha: o desinstalador nunca apaga pastas do usuário
InstallDir "$LOCALAPPDATA\Programs\ArchBIM"
RequestExecutionLevel user
SetCompressor /SOLID lzma

!define MUI_ICON "${ORIGEM}\archbim.ico"
!define MUI_UNICON "${ORIGEM}\archbim.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\ArchBIM.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o ArchBIM"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${ORIGEM}\licencas\GPL-3.0.txt"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"

Section "Programa"
  ; reinstalação: apaga só as pastas que pertencem ao programa
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\licencas"
  SetOutPath "$INSTDIR"
  File /r "${ORIGEM}\*.*"
  WriteUninstaller "$INSTDIR\desinstalar.exe"

  CreateShortCut "$SMPROGRAMS\${NOME}.lnk" "$INSTDIR\ArchBIM.exe"
  CreateShortCut "$DESKTOP\${NOME}.lnk" "$INSTDIR\ArchBIM.exe"

  WriteRegStr HKCU "${CHAVE}" "DisplayName" "${NOME}"
  WriteRegStr HKCU "${CHAVE}" "DisplayVersion" "${VERSAO}"
  WriteRegStr HKCU "${CHAVE}" "DisplayIcon" "$INSTDIR\archbim.ico"
  WriteRegStr HKCU "${CHAVE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${CHAVE}" "UninstallString" '"$INSTDIR\desinstalar.exe"'
  WriteRegStr HKCU "${CHAVE}" "QuietUninstallString" '"$INSTDIR\desinstalar.exe" /S'
  WriteRegDWORD HKCU "${CHAVE}" "EstimatedSize" ${TAMANHO}
  WriteRegDWORD HKCU "${CHAVE}" "NoModify" 1
  WriteRegDWORD HKCU "${CHAVE}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  ; só arquivos do programa. Projetos e dados em %APPDATA%\ArchBIM não são tocados.
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\licencas"
  Delete "$INSTDIR\ArchBIM.exe"
  Delete "$INSTDIR\archbim.ico"
  Delete "$INSTDIR\codigo-fonte.zip"
  Delete "$INSTDIR\LEIA-ME.txt"
  Delete "$INSTDIR\desinstalar.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${NOME}.lnk"
  Delete "$DESKTOP\${NOME}.lnk"
  DeleteRegKey HKCU "${CHAVE}"
SectionEnd
