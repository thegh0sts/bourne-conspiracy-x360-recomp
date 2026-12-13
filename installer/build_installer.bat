@echo off
rem Builds BourneConspiracy.exe (launcher + installer) from tbc_launcher.py and the project files.
rem Run from this folder (installer\) in any terminal with Python on PATH.
rem
rem   build_installer.bat [SDK folder]
rem
rem The SDK folder is a ReXGlue SDK install made by ..\tools\build_native.bat (FSR/CAS,
rem performance patches and Skullburglar's native Vulkan renderer, the default renderer;
rem ..\tools\build_sdk.bat alone leaves the native renderer out and players get Xenos).
rem It's zipped into the exe, so the installer needs no SDK download.
rem Default: I:\rgsdk\rexglue-src\rexglue-sdk\out\install\win-amd64 if it exists. Without one, the
rem installer downloads the stock SDK from GitHub instead. SDK_ZIP (environment) names a
rem ready-made bundle zip to use instead (GitHub's build, .github\workflows\launcher.yml).
setlocal
cd /d "%~dp0"

rem Find a real Python. On some PCs "python" on PATH is only Windows' WindowsApps alias, which
rem offers the Microsoft Store and stops the build (10 Dec). PATH first, so GitHub's setup-python
rem one is used there; then the py launcher.
set "PYEXE="
for /f "delims=" %%P in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PYEXE set "PYEXE=%%P"
if not defined PYEXE for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do if not defined PYEXE set "PYEXE=%%P"
if not defined PYEXE (echo Python 3 not found: install it from python.org, or turn off the python aliases in Settings, Apps, Advanced app settings, App execution aliases. & exit /b 1)
echo Python: %PYEXE%

set "SDK_FOLDER=%~1"
if "%SDK_FOLDER%"=="" if exist "I:\rgsdk\rexglue-src\rexglue-sdk\out\install\win-amd64\lib\cmake\rexglue" set "SDK_FOLDER=I:\rgsdk\rexglue-src\rexglue-sdk\out\install\win-amd64"
rem Name of the bundled SDK: bump the suffix whenever the SDK build changes, so existing
rem installs replace their SDK on the next install or repair.
set "SDK_BUNDLE=rexglue-sdk-0.10.1-tbc29-win-amd64.zip"

echo Collecting project files into payload\project ...
if exist payload rmdir /s /q payload
mkdir payload\project\src payload\project\generated
for %%F in (tbc_manifest.toml default_functions.toml default_functions_scan.toml hooks.toml CMakeLists.txt CMakePresets.json) do copy /y "..\%%F" payload\project\ >nul || goto :missing
copy /y ..\src\*.* payload\project\src\ >nul || goto :missing
copy /y ..\generated\rexglue.cmake payload\project\generated\ >nul || goto :missing
rem The game's editions (the build picks one from the disc's default.xex: editions\README.md).
xcopy /e /i /q /y ..\cmake payload\project\cmake >nul || goto :missing
xcopy /e /i /q /y ..\editions payload\project\editions >nul || goto :missing
rem Key glyphs for the prompts (the game's build copies them beside tbc.exe as keys\).
mkdir payload\project\assets\keys
if exist ..\assets\keys\*.png copy /y ..\assets\keys\*.png payload\project\assets\keys\ >nul
rem The 3D takedown diamond pictures (keys\qte\, key_glyphs.cpp).
mkdir payload\project\assets\keys\qte
if exist ..\assets\keys\qte\*.png copy /y ..\assets\keys\qte\*.png payload\project\assets\keys\qte\ >nul
rem PlayStation button images (copied beside tbc.exe as ps\).
mkdir payload\project\assets\ps
if exist ..\assets\ps\*.png copy /y ..\assets\ps\*.png payload\project\assets\ps\ >nul
rem Shader refs (copied beside tbc.exe as pipelines\; ..\tools\shader_refs\make_refs.bat makes them).
mkdir payload\project\assets\pipelines
if exist ..\assets\pipelines\*.refs copy /y ..\assets\pipelines\*.refs payload\project\assets\pipelines\ >nul
copy /y ..\tools\tbc_config.py tbc_config.py >nul || goto :missing
mkdir payload\licenses
copy /y ..\licenses\*.txt payload\licenses\ >nul || goto :missing
copy /y ..\LICENSE payload\licenses\bourne-conspiracy-x360-recomp-LICENSE.txt >nul 2>&1

rem A ready-made SDK bundle (SDK_ZIP: the path of a zip named like SDK_BUNDLE, as GitHub's build
rem downloads from the "sdk" release) is used as it is instead of zipping an SDK folder.
if defined SDK_ZIP (
  if not exist "%SDK_ZIP%" (
    echo SDK_ZIP "%SDK_ZIP%" doesn't exist.
    exit /b 1
  )
  echo Using the SDK bundle %SDK_ZIP%
  mkdir payload\sdk
  copy /y "%SDK_ZIP%" "payload\sdk\%SDK_BUNDLE%" >nul || goto :fail
) else if "%SDK_FOLDER%"=="" (
  echo No SDK folder: the installer will download the stock ReXGlue SDK.
) else (
  if not exist "%SDK_FOLDER%\lib\cmake\rexglue" (
    echo "%SDK_FOLDER%" doesn't look like a ReXGlue SDK install.
    exit /b 1
  )
  rem NVIDIA Nsight Aftermath's DLL (GPU crash dumps, src\aftermath.cpp) goes into the SDK's bin\, so the bundle
  rem carries it and the game's build copies it beside tbc.exe. NVIDIA's licence lets it ship with the game, not in
  rem the repository: it comes from the SDK download (TBC_AFTERMATH_DLL, else an NVIDIA_Nsight_Aftermath_SDK_*
  rem folder beside this repository).
  call :aftermath
  echo Packing the SDK from %SDK_FOLDER% ...
  mkdir payload\sdk
  rem Without share\vulkan (the Vulkan registry: reference data nothing reads at build or run time).
  "%PYEXE%" -c "import os,sys,zipfile; src=sys.argv[1]; z=zipfile.ZipFile(sys.argv[2],'w',zipfile.ZIP_DEFLATED); [z.write(os.path.join(d,f), os.path.relpath(os.path.join(d,f),src)) for d,_,fs in os.walk(src) if not os.path.relpath(d,src).replace(os.sep,'/').startswith('share/vulkan') for f in fs]; z.close()" "%SDK_FOLDER%" "payload\sdk\%SDK_BUNDLE%" || goto :fail
)

echo Installing PyInstaller (first time only) ...
"%PYEXE%" -m pip install --upgrade pyinstaller || goto :fail

echo Building the installer ...
"%PYEXE%" -m PyInstaller --noconfirm --onefile --windowed --name BourneConspiracy --icon icon.ico --add-data "payload;payload" --add-data "icon.ico;." --add-data "art;art" tbc_launcher.py || goto :fail

echo.
echo Done: %~dp0dist\BourneConspiracy.exe
exit /b 0

:aftermath
set "AFTERMATH_DLL=%TBC_AFTERMATH_DLL%"
if not defined AFTERMATH_DLL for /d %%D in ("%~dp0..\..\NVIDIA_Nsight_Aftermath_SDK_*") do if exist "%%D\lib\x64\GFSDK_Aftermath_Lib.x64.dll" set "AFTERMATH_DLL=%%D\lib\x64\GFSDK_Aftermath_Lib.x64.dll"
if defined AFTERMATH_DLL if exist "%AFTERMATH_DLL%" (
  echo Nsight Aftermath: %AFTERMATH_DLL%
  copy /y "%AFTERMATH_DLL%" "%SDK_FOLDER%\bin\" >nul
  exit /b 0
)
if exist "%SDK_FOLDER%\bin\GFSDK_Aftermath_Lib.x64.dll" (
  echo Nsight Aftermath: already in the SDK's bin
  exit /b 0
)
echo WARNING: GFSDK_Aftermath_Lib.x64.dll not found ^(set TBC_AFTERMATH_DLL^): the bundle has no GPU crash dumps.
exit /b 0

:missing
echo A project file is missing. Run this from the installer folder inside the project.
exit /b 1
:fail
echo Build failed, see the messages above.
exit /b 1
