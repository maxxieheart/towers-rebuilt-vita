# The Towers Rebuilt - makes the installer program: build\installer\TowersRebuiltInstaller.exe (one file, Python inside).
#   & tools\installer\build_installer.ps1          (PowerShell, from the project folder; needs Python 3 with PyInstaller:
#                                                   python -m pip install --user pyinstaller)
# The program holds only this project's own tools (tools/installer, tools/formats' disc readers and video / text code,
# tools/lang_files.py, tools/hd_pack.py and hd_textures.py with numpy and Pillow, tools/vita_livearea.py and vita_trophies.py,
# tools/lang/names.glyphs): no game data. It is meant for the Releases page beside LOTR.vpk.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path "$PSScriptRoot\..\..").Path
$out = "$repo\build\installer"
New-Item -ItemType Directory -Force $out | Out-Null
$sep = ';'
# the music helper (xadpcm.c -> xadpcm.dll: the European disc's WMA music into Xbox ADPCM, quickly), with MSYS2's gcc
$gcc = 'C:\msys64\ucrt64\bin\gcc.exe'
if (-not (Test-Path $gcc)) { throw "MSYS2's gcc not found ($gcc): needed for xadpcm.dll" }
$path0 = $env:PATH
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"      # (gcc finds its parts there; put back before Python runs)
& $gcc -O2 -shared -static-libgcc -o "$out\xadpcm.dll" "$repo\tools\installer\xadpcm.c"
$env:PATH = $path0
if ($LASTEXITCODE) { throw "gcc failed ($LASTEXITCODE)" }
$ErrorActionPreference = 'Continue'   # (PyInstaller writes its progress to stderr; its exit code decides)
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name TowersRebuiltInstaller `
  --distpath "$out" --workpath "$out\work" --specpath "$out" `
  --paths "$repo\tools\formats" --paths "$repo\tools" --paths "$repo\tools\installer" `
  --hidden-import video --hidden-import sound --hidden-import bfutil --hidden-import text --hidden-import textures `
  --hidden-import lang_files --hidden-import xiso --hidden-import iso9660 --hidden-import xbox_adpcm `
  --hidden-import hd_pack --hidden-import hd_textures --hidden-import vita_livearea --hidden-import vita_trophies `
  --exclude-module PIL.ImageQt --exclude-module PIL.ImageTk --exclude-module matplotlib --exclude-module scipy `
  --add-data "$repo\tools\lang\names.glyphs${sep}." `
  --add-data "$repo\tools\installer\fonts${sep}fonts" `
  --add-binary "$out\xadpcm.dll${sep}." `
  "$repo\tools\installer\towers_installer.py"
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code) { throw "PyInstaller failed ($code)" }
Get-Item "$out\TowersRebuiltInstaller.exe" | Select-Object Name, Length, LastWriteTime
