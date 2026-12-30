<#
  One-time setup that makes Frank fully portable. Frank.bat runs this for you
  when something is missing, so you normally never start it yourself.

  Downloads a no-install Python (plus the ZIM and PDF readers) and a
  no-install Ollama into the runtime folder next to this Frank folder, and
  creates "Start Frank.bat" in the top folder. After that, the whole top folder
  (e.g. S:\OLLM) can be copied to a USB drive and run on any Windows PC.

  Layout (Frank.bat moves an older drive into it by itself; see kb\layout.py):
     <root>\Start Frank.bat
     <root>\Library\           downloads, your documents, built packs
     <root>\Saved from the web\
     <root>\Frank data\        settings, memory, tests, reports
     <root>\models\            Ollama models
     <root>\Program\Frank\     this folder (code)
     <root>\Program\runtime\   portable Python and Ollama (NVIDIA + CPU)
#>
param(
    [string]$PythonVersion = "3.13.17",
    [switch]$SkipOllama,
    [switch]$SkipPython
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # makes Invoke-WebRequest far faster
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$here    = Split-Path -Parent $MyInvocation.MyCommand.Path
$root    = Split-Path -Parent $here
$runtime = Join-Path $root "runtime"
if ((Split-Path -Leaf $root) -ieq "Program") {
    # Tidied drive: the runtime sits next to the program, the models one folder up.
    $runtime = Join-Path $root "runtime"
    $root    = Split-Path -Parent $root
}
$dl      = Join-Path $runtime "downloads"
New-Item -ItemType Directory -Force -Path $runtime, $dl, (Join-Path $root "models") | Out-Null

function Get-File($url, $dest) {
    if (Test-Path $dest) { Write-Host "  already downloaded: $(Split-Path -Leaf $dest)"; return }
    Write-Host "  downloading $url"
    Invoke-WebRequest -Uri $url -OutFile "$dest.part" -UseBasicParsing
    Move-Item "$dest.part" $dest
}

if (-not $SkipPython) {
    Write-Host "`n[1/2] Portable Python $PythonVersion"
    $zip = Join-Path $dl "python-$PythonVersion-embed-amd64.zip"
    Get-File "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" $zip
    $py = Join-Path $runtime "python"
    if (Test-Path $py) { Remove-Item -Recurse -Force $py }
    Expand-Archive $zip -DestinationPath $py
    # The embeddable Python only searches folders listed in its ._pth file:
    # add the Frank folder (relative, so any drive letter works) and turn on
    # site-packages so pip can install the ZIM/PDF readers onto the drive.
    $pth = Get-ChildItem $py -Filter "python*._pth" | Select-Object -First 1
    $lines = (Get-Content $pth.FullName) -replace '^#\s*import site', 'import site'
    $lines += "..\..\$appName"
    Set-Content -Path $pth.FullName -Value $lines
    $pyexe = Join-Path $py "python.exe"
    Write-Host "  installing pip, the ZIM reader (libzim) and the PDF reader (pypdf)..."
    $getpip = Join-Path $dl "get-pip.py"
    Get-File "https://bootstrap.pypa.io/get-pip.py" $getpip
    & $pyexe $getpip --no-warn-script-location --disable-pip-version-check | Out-Null
    & $pyexe -m pip install --no-warn-script-location --disable-pip-version-check libzim pypdf | Out-Null
    & $pyexe -c "import libzim, pypdf, sqlite3; print('  readers OK')"
    Write-Host "  OK: $py"
}

if (-not $SkipOllama) {
    Write-Host "`n[2/2] Portable Ollama (about 1-2 GB, includes NVIDIA GPU support)"
    $zip = Join-Path $dl "ollama-windows-amd64.zip"
    Get-File "https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip" $zip
    $ol = Join-Path $runtime "ollama"
    if (Test-Path $ol) { Remove-Item -Recurse -Force $ol }   # Ollama says: remove old versions first
    Expand-Archive $zip -DestinationPath $ol
    Write-Host "  OK: $ol"
}

# A launcher in the top folder, so on a USB drive there's one obvious thing to click.
$top = Join-Path $root "Start Frank.bat"
# Same text as kb\layout.py LAUNCHER_BODY: starts Program\Frank (or an older Frank folder).
$launcher = @(
    '@echo off',
    'if defined FRANK_APP exit /b',
    'rem Start Frank. Your files: Library, Saved from the web, Frank data. The program is in Program.',
    'if exist "%~dp0Program\Frank\Frank.bat" call "%~dp0Program\Frank\Frank.bat" %* & exit /b',
    'if exist "%~dp0Frank\Frank.bat" call "%~dp0Frank\Frank.bat" %* & exit /b',
    'echo Frank''s program folder is missing (Program\Frank).& pause'
)
Set-Content -Path $top -Encoding ASCII -Value ($launcher -join "`r`n")

$models = Join-Path $root "models"
$hasModels = Test-Path (Join-Path $models "manifests")
Write-Host "`nDone."
Write-Host "  Models folder: $models  $(if ($hasModels) {'(has models)'} else {'(EMPTY - see below)'})"
if (-not $hasModels) {
    Write-Host "  No models yet: once Frank opens, go to Setup and click Download on qwen3:8b."
}
Write-Host "  The downloads in $dl can be deleted to save space."
Write-Host "  From now on, start Frank with: $top"
