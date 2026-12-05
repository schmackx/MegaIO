# Baut MegaIO.exe (PyInstaller) und daraus den Installer (Inno Setup).
# Aufruf im Projektordner:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Ergebnis:                 dist\installer\MegaIO-Setup-<Version>.exe
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Assert-LastExit($step) {
    if ($LASTEXITCODE -ne 0) { throw "$step ist fehlgeschlagen (Code $LASTEXITCODE)." }
}

$match = Select-String -Path "app\__init__.py" -Pattern '__version__\s*=\s*"(\d+\.\d+\.\d+)"'
if (-not $match) { throw "Keine Versionsnummer in app\__init__.py gefunden." }
$version = $match.Matches[0].Groups[1].Value

$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 fehlt. Installieren mit: winget install JRSoftware.InnoSetup" }

Write-Host "== MegaIO $version =="
py packaging\make_icon.py build\MegaIO.ico
Assert-LastExit "Icon erzeugen"

# Firmware für alle Boards übersetzen und avrdude bereitlegen
py packaging\build_firmware.py
Assert-LastExit "Firmware"

py -m PyInstaller --noconfirm --clean --log-level WARN --windowed --onedir --name MegaIO `
    --icon "$root\build\MegaIO.ico" --add-data "$root\firmware\hex;firmware/hex" --add-data "$root\build\avrdude;avrdude" `
    --add-data "$root\firmware\MegaIO;firmware/MegaIO" --add-data "$root\examples;examples" `
    --distpath dist --workpath build --specpath build main.py
Assert-LastExit "PyInstaller"

# Compiler für Treiberpakete: erst nach PyInstaller kopieren, damit es seine DLLs nicht anfasst
Copy-Item -Recurse -Force "build\toolchain" "dist\MegaIO\_internal\toolchain"

& $iscc /Qp "/DAppVersion=$version" packaging\MegaIO.iss
Assert-LastExit "Inno Setup"

Write-Host "Fertig: dist\installer\MegaIO-Setup-$version.exe"
