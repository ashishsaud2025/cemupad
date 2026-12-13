@echo off
rem run from the "x64 Native Tools Command Prompt for VS 2022"
set ROOT=%~dp0..\
set SLN=%ROOT%third_party\botw-mousecam\botw-mousecam-rewrite.sln
msbuild "%SLN%" /t:mod_dll /p:Configuration=Release /p:Platform=x64 /m
if errorlevel 1 exit /b 1
if not exist "%ROOT%mousecam" mkdir "%ROOT%mousecam"
copy /Y "%ROOT%third_party\botw-mousecam\bin\Release\botw-mousecam-rewrite.dll" "%ROOT%mousecam\"
