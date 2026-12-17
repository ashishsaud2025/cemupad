@echo off
rem Usage, from the repo root: scripts\release.bat v0.5
rem Builds the mod DLL and the exe, zips them and publishes a GitHub release.
rem Works from any folder; the release files all land in release\.
setlocal
cd /d "%~dp0.."

set "VER=%~1"
set "ZIP=release\CemuPad-%~1.zip"
set "DLL=mousecam\botw-mousecam-rewrite.dll"
set "MSG=Usage, from the repo root: scripts\release.bat v0.5"
if "%VER%"=="" goto fail
if not "%VER:~0,1%"=="v" goto fail

set "MSG=git, py and gh must be installed. For gh: winget install GitHub.cli"
where git >nul 2>nul || goto fail
where py >nul 2>nul || goto fail
where gh >nul 2>nul || goto fail
set "MSG=Not signed in to GitHub. Run: gh auth login"
gh auth status >nul 2>nul || goto fail
set "MSG=docs\release-notes.md is missing."
if not exist docs\release-notes.md goto fail
set "MSG=You have uncommitted changes. Commit them first."
git diff --quiet HEAD || goto fail
set "MSG=%VER% already exists. Pick a new version."
git rev-parse -q --verify "refs/tags/%VER%" >nul 2>nul && goto fail
git ls-remote --exit-code --tags origin "refs/tags/%VER%" >nul 2>nul && goto fail

echo === Installing Python packages
set "MSG=pip install failed."
py -m pip install -q -r requirements.txt pyinstaller || goto fail

echo === Building the mouse camera DLL
where msbuild >nul 2>nul && goto build_dll
set "MSG=Visual Studio 2022 with the C++ desktop workload was not found."
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSWHERE%" goto fail
set "VSDIR="
for /f "usebackq delims=" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSDIR=%%i"
if not defined VSDIR goto fail
call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" >nul || goto fail
cd /d "%~dp0.."

:build_dll
set "MSG=DLL build failed."
call scripts\build_mod.bat || goto fail
if not exist "%DLL%" goto fail

echo === Building CemuPad.exe
set "MSG=Exe build failed. Close CemuPad if it is running."
py -m PyInstaller --noconfirm --clean --onefile --windowed --name CemuPad --icon "%CD%\docs\cemupad.ico" --specpath build --add-data "%CD%\%DLL%;mousecam" --add-data "%CD%\docs\keyboard-mapping.png;docs" --add-data "%CD%\docs\controller-labels.png;docs" --add-data "%CD%\docs\cemupad-icon.png;docs" --collect-all vgamepad src\pad_gui.py || goto fail

echo === Zipping
set "MSG=Could not create the zip."
if not exist release mkdir release
copy /y dist\CemuPad.exe release\ >nul || goto fail
copy /y LICENSE release\ >nul || goto fail
copy /y third_party\botw-mousecam\LICENSE release\MOUSECAM-LICENSE >nul || goto fail
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; Compress-Archive -Force -Path 'release\CemuPad.exe','release\LICENSE','release\MOUSECAM-LICENSE' -DestinationPath '%ZIP%'" || goto fail

echo.
echo Ready to publish %VER% with %ZIP% and docs\release-notes.md
set "OK="
set /p "OK=Publish now? [y/N] "
set "MSG=Not published. The zip is ready."
if /i not "%OK%"=="y" goto fail

set "MSG=git push failed."
git push origin HEAD || goto fail
set "SHA="
for /f %%i in ('git rev-parse HEAD') do set "SHA=%%i"
set "MSG=Release failed."
gh release create "%VER%" "%ZIP%" --title "CemuPad %VER%" --notes-file docs\release-notes.md --target %SHA% || goto fail
git fetch --tags >nul 2>nul
echo Released %VER%.
exit /b 0

:fail
echo.
echo %MSG%
exit /b 1
