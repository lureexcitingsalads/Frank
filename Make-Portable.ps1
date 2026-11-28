<#
  Make OffLM fully portable: downloads a no-install Python and a no-install
  Ollama into ..\runtime, next to this OffLM folder. Run once, on a PC with
  internet. After that, the whole parent folder (e.g. S:\OLLM) can be copied
  to any drive and started on any Windows PC with OffLM-Portable.bat.

  Run it:  right-click > "Run with PowerShell"
     or:   powershell -ExecutionPolicy Bypass -File .\Make-Portable.ps1

  Layout it creates:
     <root>\OffLM\            this folder (code, packs)
     <root>\models\           Ollama models
     <root>\runtime\python\   portable Python
     <root>\runtime\ollama\   portable Ollama (NVIDIA + CPU)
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
$appName = Split-Path -Leaf $here
$runtime = Join-Path $root "runtime"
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
    # The embeddable Python only searches folders listed in its ._pth file,
    # so add the OffLM folder (relative, so it still works on another drive letter).
    $pth = Get-ChildItem $py -Filter "python*._pth" | Select-Object -First 1
    Add-Content -Path $pth.FullName -Value "..\..\$appName"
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

$models = Join-Path $root "models"
$hasModels = Test-Path (Join-Path $models "manifests")
Write-Host "`nDone."
Write-Host "  Models folder: $models  $(if ($hasModels) {'(has models)'} else {'(EMPTY - see below)'})"
if (-not $hasModels) {
    Write-Host "  To add a model to the portable drive, start OffLM-Portable.bat, then in another window run:"
    Write-Host "    `"$runtime\ollama\ollama.exe`" pull qwen3:8b"
}
Write-Host "  The downloads in $dl can be deleted to save space."
Write-Host "  Start OffLM with: $here\OffLM-Portable.bat"
