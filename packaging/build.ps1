# Baut MegaIO.exe (PyInstaller) und daraus den Installer (Inno Setup).
# Aufruf im Projektordner:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Ergebnis:                 dist\installer\MegaIO-Setup-<Version>.exe
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Assert-LastExit($step) {
    if ($LASTEXITCODE -ne 0) { throw "$step ist fehlgeschlagen (Code $LASTEXITCODE)." }
}

# Signieren ist freiwillig (siehe docs\Signieren.md): Es passiert nur, wenn die Umgebungsvariable
# MEGAIO_CERT den Fingerabdruck eines Code-Signing-Zertifikats im eigenen Zertifikatspeicher enthält.
$cert = $null
if ($env:MEGAIO_CERT) {
    $cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object Thumbprint -eq $env:MEGAIO_CERT
    if (-not $cert) { throw "Kein Code-Signing-Zertifikat mit dem Fingerabdruck aus MEGAIO_CERT gefunden." }
}
function Add-Signature($file) {
    if (-not $cert) { return }
    $result = Set-AuthenticodeSignature -FilePath $file -Certificate $cert -HashAlgorithm SHA256 `
        -TimestampServer "http://timestamp.digicert.com"
    if ($result.Status -ne "Valid") { throw "Signieren von $file fehlgeschlagen: $($result.StatusMessage)" }
    Write-Host "Signiert: $file"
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
py packaging\make_wizard_images.py build\wizard
Assert-LastExit "Installer-Bilder"
py tools\anleitung_pdf.py "dist\installer\MegaIO-Anleitung-$version.pdf"
Assert-LastExit "Anleitung"

# Firmware für alle Boards übersetzen und avrdude bereitlegen
py packaging\build_firmware.py
Assert-LastExit "Firmware"

py -m PyInstaller --noconfirm --clean --log-level WARN --windowed --onedir --name MegaIO `
    --icon "$root\build\MegaIO.ico" --add-data "$root\firmware\hex;firmware/hex" --add-data "$root\build\avrdude;avrdude" `
    --add-data "$root\firmware\esp;firmware/esp" --add-data "$root\build\esptool;esptool" `
    --add-data "$root\firmware\MegaIO;firmware/MegaIO" --add-data "$root\examples;examples" `
    --distpath dist --workpath build --specpath build main.py
Assert-LastExit "PyInstaller"

# Compiler für Treiberpakete: erst nach PyInstaller kopieren, damit es seine DLLs nicht anfasst
Copy-Item -Recurse -Force "build\toolchain" "dist\MegaIO\_internal\toolchain"

Add-Signature "dist\MegaIO\MegaIO.exe"
& $iscc /Qp "/DAppVersion=$version" packaging\MegaIO.iss
Assert-LastExit "Inno Setup"
Add-Signature "dist\installer\MegaIO-Setup-$version.exe"

Write-Host "Fertig: dist\installer\MegaIO-Setup-$version.exe"
if (-not $cert) { Write-Host "Hinweis: nicht signiert." }
