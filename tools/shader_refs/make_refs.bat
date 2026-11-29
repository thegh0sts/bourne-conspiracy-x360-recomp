@echo off
rem Makes the shipped shader refs, assets\pipelines\565507D4.refs, from the shader manifest your native-renderer
rem playthroughs write (Documents\tbc\cache\native\565507D4.manifest.bin) and the game's own files.
rem
rem   tools\shader_refs\make_refs.bat [game folder]
rem
rem Game folder: the extracted disc, the folder with default.xex and BourneGame\ (default: the launcher install's,
rem F:\Retail Games\BourneConspiracyPC\game). Run from any folder, in any terminal with Python on PATH.
rem
rem The manifest holds the game's shader microcode: it stays on this PC (out\ is git-ignored). The refs file holds
rem the pipeline records and, for each shader, where it is in the game's files (a cooked package and offset) plus the
rem few dwords the XDK patches into vertex shaders: that's what ships. The installer puts it beside tbc.exe as
rem pipelines\565507D4.refs, and the native renderer rebuilds those shaders from the player's own disc files at the
rem first start (kept in their cache's 565507D4.master.bin), so the first visit to a level doesn't stutter.
rem
rem Steps: merge the manifest (and a master, if the cache has one) into out\565507D4.master.bin; index it against
rem the disc (--disc: every other shader on the disc too); rebuild the refs from the disc and check every shader
rem against its hash. Run again after more play, or after a renderer change to the pipeline records.
setlocal
cd /d "%~dp0..\.."
set "GAME=%~1"
if "%GAME%"=="" set "GAME=F:\Retail Games\BourneConspiracyPC\game"
set "CACHE=%USERPROFILE%\Documents\tbc\cache\native"
set "TOOLS=tools\shader_refs"
if not exist "%GAME%\BourneGame\CookedXenon" (
  echo "%GAME%" has no BourneGame\CookedXenon. Pass the game folder: make_refs.bat "D:\...\game"
  exit /b 1
)
if not exist "%CACHE%\565507D4.manifest.bin" (
  echo No manifest in %CACHE%. Play on the native renderer first.
  exit /b 1
)

echo === Python packages (xxhash, lzallright)
python -m pip install --quiet --disable-pip-version-check xxhash lzallright || goto :fail

echo === 1/3 Merging the manifest into out\565507D4.master.bin
if not exist out mkdir out
set "INPUTS="%CACHE%\565507D4.manifest.bin""
if exist "%CACHE%\565507D4.master.bin" set INPUTS=%INPUTS% "%CACHE%\565507D4.master.bin"
python %TOOLS%\pipeline_manifest.py merge out\565507D4.master.bin %INPUTS% || goto :fail
python %TOOLS%\pipeline_manifest.py stats out\565507D4.master.bin

echo === 2/3 Finding each shader in the game's files (a few minutes)
if not exist assets\pipelines mkdir assets\pipelines
python %TOOLS%\shader_refs.py index out\565507D4.master.bin assets\pipelines\565507D4.refs --game "%GAME%" --disc || goto :fail

echo === 3/3 Rebuilding the shaders from the refs and the disc, checked against their hashes
python %TOOLS%\shader_refs.py rebuild assets\pipelines\565507D4.refs out\565507D4.check.bin --game "%GAME%" || goto :fail
python %TOOLS%\shader_refs.py stats assets\pipelines\565507D4.refs

for %%F in (assets\pipelines\565507D4.refs) do echo.& echo Done: %%~fF (%%~zF bytes)
echo Commit it (git add assets/pipelines/565507D4.refs); the next game build copies it beside tbc.exe as pipelines\.
exit /b 0

:fail
echo Failed, see the messages above.
exit /b 1
