@echo off
chcp 65001 >nul
echo ============================================
echo   CaseMapper - 打包脚本
echo ============================================
echo.
echo 此过程需要 3-5 分钟，请耐心等待...
echo 请勿关闭此窗口！
echo.
echo 开始打包...
echo.
python run_build.py
if %ERRORLEVEL% EQU 0 (
    echo.
    echo ============================================
    echo   打包成功！生成文件位于 dist\CaseMapper\CaseMapper.exe
    echo ============================================
    echo.
    if exist "dist\CaseMapper\CaseMapper.exe" (
        echo 正在打开输出目录...
        explorer "dist\CaseMapper"
    )
) else (
    echo.
    echo ============================================
    echo   打包失败！
    echo ============================================
    echo.
    echo 请检查错误信息并重试。
)
echo.
pause
