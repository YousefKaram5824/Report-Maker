@echo off
setlocal
cd /d "%~dp0"

REM Auto-detect JDK 1.7 (preferred for JasperReports 5.6.0) or JDK 11
if exist "C:\Program Files\Java\jdk1.7.0_80\bin\javac.exe" (
    set "JAVA_HOME=C:\Program Files\Java\jdk1.7.0_80"
    set "PATH=%JAVA_HOME%\bin;%PATH%"
) else if exist "C:\Program Files\Java\jdk-11\bin\javac.exe" (
    set "JAVA_HOME=C:\Program Files\Java\jdk-11"
    set "PATH=%JAVA_HOME%\bin;%PATH%"
)

REM Auto-detect iReport 5.6.0
set "JASPER_ARG="
if exist "C:\Program Files (x86)\Jaspersoft\iReport-5.6.0" (
    set "JASPER_ARG=--jasper-home ""C:\Program Files (x86)\Jaspersoft\iReport-5.6.0"""
) else if exist "C:\Program Files\Jaspersoft\iReport-5.6.0" (
    set "JASPER_ARG=--jasper-home ""C:\Program Files\Jaspersoft\iReport-5.6.0"""
)

echo Starting HMIS JRXML Studio v5 on http://127.0.0.1:8765 ...
start "" http://127.0.0.1:8765

py -3.12 hmis_jrxml_studio_5.py --host 127.0.0.1 --port 8765 %JASPER_ARG% %*
if errorlevel 1 (
    py hmis_jrxml_studio_5.py --host 127.0.0.1 --port 8765 %JASPER_ARG% %*
)
endlocal
