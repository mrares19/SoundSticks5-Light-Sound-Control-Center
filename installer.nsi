Unicode true
; ==============================================================================
; SoundStick 5 声光控制中心 - 官方级 Windows 安装包制作脚本 (NSIS)
; ==============================================================================

SetCompressor /SOLID lzma

!include "MUI2.nsh"
!include "FileFunc.nsh"

; ------------------------------------------------------------------------------
; 基本属性定义
; ------------------------------------------------------------------------------
!define PRODUCT_NAME "SoundStick 5 声光控制中心"
!define PRODUCT_SHORT_NAME "SoundStick 5"
!define PRODUCT_VERSION "1.0.0"
!define PRODUCT_PUBLISHER "SoundSticks5 Community (unofficial)"
!define PRODUCT_EXE "SoundStick 5 声光控制中心.exe"
!define PRODUCT_UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SoundStick5"

Name "${PRODUCT_NAME}"
OutFile "dist\SoundStick 5 声光控制中心_Setup_v1.0.0.exe"
InstallDir "$LOCALAPPDATA\Programs\SoundStick 5 声光控制中心"
InstallDirRegKey HKCU "Software\SoundStick 5 声光控制中心" "InstallPath"
RequestExecutionLevel user

; 图标设置
!define MUI_ICON "resources\soundsticks5.ico"
!define MUI_UNICON "resources\soundsticks5.ico"

; ------------------------------------------------------------------------------
; 界面配置 (Modern UI 2)
; ------------------------------------------------------------------------------
!define MUI_ABORTWARNING
!define MUI_HEADERIMAGE
!define MUI_WELCOMEFINISHPAGE_BITMAP_NO_STRETCH

; 欢迎页面
!insertmacro MUI_PAGE_WELCOME

; 许可协议页面
!insertmacro MUI_PAGE_LICENSE "LICENSE-CODE"

; 安装路径选择页面
!insertmacro MUI_PAGE_DIRECTORY

; 安装过程页面
!insertmacro MUI_PAGE_INSTFILES

; 完成页面
!define MUI_FINISHPAGE_RUN "$INSTDIR\${PRODUCT_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立即启动 ${PRODUCT_NAME}"
!insertmacro MUI_PAGE_FINISH

; 卸载页面
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

; 语言支持 (首选中简)
!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

; ------------------------------------------------------------------------------
; 版本资源元数据
; ------------------------------------------------------------------------------
VIProductVersion "1.0.0.0"
VIAddVersionKey /LANG=2052 "ProductName" "${PRODUCT_NAME}"
VIAddVersionKey /LANG=2052 "CompanyName" "${PRODUCT_PUBLISHER}"
VIAddVersionKey /LANG=2052 "LegalCopyright" "Copyright (C) 2026 mrares19. Licensed under Apache-2.0."
VIAddVersionKey /LANG=2052 "FileDescription" "${PRODUCT_NAME} 安装向导"
VIAddVersionKey /LANG=2052 "FileVersion" "${PRODUCT_VERSION}.0"
VIAddVersionKey /LANG=2052 "ProductVersion" "${PRODUCT_VERSION}"

; ------------------------------------------------------------------------------
; 安装主体段
; ------------------------------------------------------------------------------
Section "MainSection" SEC01
    SetOutPath "$INSTDIR"
    SetOverwrite on

    ; 复制编译生成的全部发布文件
    File /r "dist\SoundStick 5 声光控制中心\*.*"

    ; 写入安装路径注册表
    WriteRegStr HKCU "Software\SoundStick 5 声光控制中心" "InstallPath" "$INSTDIR"

    ; 生成卸载程序
    WriteUninstaller "$INSTDIR\Uninstall.exe"

    ; 创建桌面快捷方式
    CreateShortCut "$DESKTOP\${PRODUCT_NAME}.lnk" "$INSTDIR\${PRODUCT_EXE}" "" "$INSTDIR\${PRODUCT_EXE}" 0

    ; 创建开始菜单项
    CreateDirectory "$SMPROGRAMS\${PRODUCT_NAME}"
    CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk" "$INSTDIR\${PRODUCT_EXE}" "" "$INSTDIR\${PRODUCT_EXE}" 0
    CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\卸载 ${PRODUCT_NAME}.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\Uninstall.exe" 0

    ; 写入 Windows 系统卸载注册表 (控制面板/设置 -> 已安装应用可见)
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "DisplayName" "${PRODUCT_NAME}"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "DisplayIcon" "$INSTDIR\${PRODUCT_EXE},0"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "DisplayVersion" "${PRODUCT_VERSION}"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "Publisher" "${PRODUCT_PUBLISHER}"
    WriteRegDWORD HKCU "${PRODUCT_UNINST_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${PRODUCT_UNINST_KEY}" "NoRepair" 1

    ; 计算安装目录总大小 (KB)
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    IntFmt $0 "0x%08X" $0
    WriteRegDWORD HKCU "${PRODUCT_UNINST_KEY}" "EstimatedSize" "$0"
SectionEnd

; ------------------------------------------------------------------------------
; 卸载段
; ------------------------------------------------------------------------------
Section "Uninstall"
    ; 尝试安全退出正在运行的实例
    nsExec::Exec 'taskkill /F /IM "${PRODUCT_EXE}"'

    ; 删除快捷方式
    Delete "$DESKTOP\${PRODUCT_NAME}.lnk"
    Delete "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk"
    Delete "$SMPROGRAMS\${PRODUCT_NAME}\卸载 ${PRODUCT_NAME}.lnk"
    RMDir "$SMPROGRAMS\${PRODUCT_NAME}"

    ; 删除开机自启项 (若已开启)
    DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "SoundStick5Controller"

    ; 删除卸载注册表与配置
    DeleteRegKey HKCU "${PRODUCT_UNINST_KEY}"
    DeleteRegKey HKCU "Software\SoundStick 5 声光控制中心"

    ; 删除安装目录所有文件
    RMDir /r "$INSTDIR"
SectionEnd