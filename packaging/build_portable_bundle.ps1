<#
.SYNOPSIS
  Assemble a self-contained, no-install "portable bundle" of the JMeter report
  generator that runs on machines where you cannot install Python or LibreOffice.

.DESCRIPTION
  Produces a single folder:

      jmeter-report-portable\
        run_report.bat        <- the entry point JMeter / CI / a human calls
        run.py
        jmeter_report\        <- the tool source
        sla.example.yaml
        python\               <- bundled Python 3.12 (embeddable) + deps
        libreoffice\          <- bundled LibreOffice (extracted, not installed)

  Copy that folder to the target machine. Nothing is installed there; the .bat
  finds python\ and libreoffice\ relative to itself.

.PARAMETER PythonSource
  A working Python directory to bundle. Default: C:\jrpy (the embeddable env
  already set up with pandas/matplotlib/python-docx/PyYAML).

.PARAMETER LibreOfficeSource
  A LibreOffice program root to bundle (the folder whose child is program\soffice.exe).
  Default: C:\jrlo (extracted via `msiexec /a`).

.PARAMETER OutDir
  Where to build the bundle. Default: .\dist\jmeter-report-portable

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File packaging\build_portable_bundle.ps1

.NOTES
  If you don't already have a bundled Python/LibreOffice, see DEPLOYMENT.md for
  how to create them (embeddable Python zip + `msiexec /a` extract).
#>
[CmdletBinding()]
param(
  [string]$PythonSource = "C:\jrpy",
  [string]$LibreOfficeSource = "C:\jrlo",
  [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"

# Project root = parent of this script's folder
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjRoot  = Split-Path -Parent $ScriptDir

if (-not $OutDir) { $OutDir = Join-Path $ProjRoot "dist\jmeter-report-portable" }

Write-Host "== Building portable bundle ==" -ForegroundColor Cyan
Write-Host "  project     : $ProjRoot"
Write-Host "  python src  : $PythonSource"
Write-Host "  libre src   : $LibreOfficeSource"
Write-Host "  output      : $OutDir"

# --- sanity checks ---
if (-not (Test-Path (Join-Path $PythonSource "python.exe"))) {
  throw "No python.exe in PythonSource '$PythonSource'. See DEPLOYMENT.md to create it."
}
$soffice = Join-Path $LibreOfficeSource "program\soffice.exe"
$haveLO = Test-Path $soffice
if (-not $haveLO) {
  Write-Warning "No soffice.exe in '$LibreOfficeSource\program'. Bundle will be built WITHOUT LibreOffice; PDF generation will require --no-pdf or a system LibreOffice on the target."
}

# --- fresh output dir ---
if (Test-Path $OutDir) { Remove-Item $OutDir -Recurse -Force }
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

# --- 1. copy the tool source (code only, no build artifacts) ---
Write-Host "Copying tool source..." -ForegroundColor Green
Copy-Item (Join-Path $ProjRoot "jmeter_report") (Join-Path $OutDir "jmeter_report") -Recurse -Force
# drop caches
Get-ChildItem $OutDir -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
  Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

foreach ($f in @("run.py", "run_report.bat", "sla.example.yaml", "README.md")) {
  $src = Join-Path $ProjRoot $f
  if (Test-Path $src) { Copy-Item $src (Join-Path $OutDir $f) -Force }
}

# --- 2. bundle Python ---
Write-Host "Bundling Python (this copies the interpreter + installed packages)..." -ForegroundColor Green
Copy-Item $PythonSource (Join-Path $OutDir "python") -Recurse -Force
# remove pip caches to slim it down
$pyCache = Join-Path $OutDir "python\Lib\site-packages\pip\_vendor\cachecontrol"
# (best-effort slimming; ignore if absent)
Get-ChildItem (Join-Path $OutDir "python") -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
  Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

# --- 3. bundle LibreOffice (optional) ---
if ($haveLO) {
  Write-Host "Bundling LibreOffice (large, ~600MB extracted)..." -ForegroundColor Green
  New-Item -ItemType Directory -Path (Join-Path $OutDir "libreoffice") -Force | Out-Null
  # copy the program\ + share\ trees that soffice needs
  foreach ($sub in @("program", "share", "presets", "readmes")) {
    $s = Join-Path $LibreOfficeSource $sub
    if (Test-Path $s) {
      Copy-Item $s (Join-Path $OutDir "libreoffice\$sub") -Recurse -Force
    }
  }
}

# --- 4. write a tiny version stamp ---
$stamp = @{
  built        = (Get-Date).ToString("s")
  python       = (& (Join-Path $OutDir "python\python.exe") --version 2>&1) -join ""
  libreoffice  = if ($haveLO) { "bundled" } else { "not bundled" }
} | ConvertTo-Json
Set-Content -Path (Join-Path $OutDir "BUNDLE_INFO.json") -Value $stamp -Encoding UTF8

$sizeMB = [math]::Round(((Get-ChildItem $OutDir -Recurse | Measure-Object Length -Sum).Sum / 1MB), 0)
Write-Host ""
Write-Host "== Bundle ready ==" -ForegroundColor Cyan
Write-Host "  $OutDir  (~$sizeMB MB)"
Write-Host ""
Write-Host "Next: copy that folder to the target machine and call, from anywhere:" -ForegroundColor Yellow
Write-Host "    <folder>\run_report.bat  results.jtl  -o report_out"
Write-Host ""
Write-Host "To distribute as one file, zip it:" -ForegroundColor Yellow
Write-Host "    Compress-Archive -Path '$OutDir\*' -DestinationPath jmeter-report-portable.zip"
