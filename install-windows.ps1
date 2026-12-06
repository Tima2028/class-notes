# Class Notes - installer for Windows 10 / 11.
#
# Easiest: double-click "Install Class Notes.bat" (it runs this file).
# Or in PowerShell:  powershell -ExecutionPolicy Bypass -File install-windows.ps1
#   -Uninstall    remove the shortcuts (your recordings and notes stay in the folder)
#   -NoStart      install only: do not open the app and never wait for Enter (automatic checks)
#
# What it does: finds Python 3.10+ (installs Python 3.12 for you if there is none),
# copies the app to %USERPROFILE%\ClassNotes, installs its packages into a private .venv
# folder there, adds Class Notes to the Start menu and the desktop, and opens it.
param([switch]$Uninstall, [switch]$NoStart)
# "Continue": native programs (py, pip) write notes to stderr, which "Stop" would turn into
# errors in Windows PowerShell 5.1; failures are checked with $LASTEXITCODE / -ErrorAction instead.
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"

$Target   = Join-Path $env:USERPROFILE "ClassNotes"
$Zip      = "https://github.com/Tima2028/class-notes/archive/refs/heads/main.zip"
$StartLnk = Join-Path ([Environment]::GetFolderPath("Programs")) "Class Notes.lnk"
$DeskLnk  = Join-Path ([Environment]::GetFolderPath("Desktop")) "Class Notes.lnk"

function Say($text)  { Write-Host ""; Write-Host $text -ForegroundColor Cyan }
function Fail($text) {
    Write-Host ""; Write-Host $text -ForegroundColor Red
    if (-not $NoStart) { Read-Host "Press Enter to close" }
    exit 1
}

if ($Uninstall) {
    Remove-Item -LiteralPath $StartLnk, $DeskLnk -ErrorAction SilentlyContinue
    Write-Host "Removed the shortcuts. Your recordings and notes are still in $Target."
    Write-Host "To delete everything, delete that folder in File Explorer."
    exit 0
}

# ---- 1. the app's files --------------------------------------------------------------------
Say "1/4  Getting Class Notes..."
$Here = if ($PSScriptRoot) { $PSScriptRoot } else { "" }
if ($Here -and (Test-Path -LiteralPath (Join-Path $Here "app.py"))) {
    $Source = $Here
} else {   # run as a one-liner from the internet: download the app
    $tmp = Join-Path $env:TEMP "class-notes-download"
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path $tmp | Out-Null
    Invoke-WebRequest -Uri $Zip -OutFile (Join-Path $tmp "app.zip") -UseBasicParsing -ErrorAction Stop
    Expand-Archive -LiteralPath (Join-Path $tmp "app.zip") -DestinationPath $tmp -Force -ErrorAction Stop
    $Source = (Get-ChildItem -LiteralPath $tmp -Directory | Select-Object -First 1).FullName
}
New-Item -ItemType Directory -Path $Target -Force | Out-Null
if ((Resolve-Path -LiteralPath $Source).Path -ne (Resolve-Path -LiteralPath $Target).Path) {
    # only the app's own files; recordings, notes and settings already in $Target stay
    Get-ChildItem -LiteralPath $Source -Force | Where-Object { $_.Name -notin @(".git", ".venv") } |
        Copy-Item -Destination $Target -Recurse -Force -ErrorAction Stop
}
Write-Host "OK  ($Target)"

# ---- 2. Python -----------------------------------------------------------------------------
Say "2/4  Checking Python..."
function Find-Python {
    $candidates = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in "3.12", "3.13", "3.11", "3.10") {
            $p = & py "-$v" -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $p) { $candidates += $p.Trim() }
        }
    }
    $candidates += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
    foreach ($p in $candidates) {
        & $p -c "import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] < (3, 14) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { return $p }
    }
    return $null
}
$Python = Find-Python
if (-not $Python) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Fail "Python is needed. Install Python 3.12 from https://www.python.org/downloads/ and run this installer again."
    }
    Write-Host "Installing Python 3.12 (only for you, no admin needed)..."
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
    $Python = Find-Python
    if (-not $Python) { Fail "Python did not install. Install Python 3.12 from https://www.python.org/downloads/ and run this again." }
}
Write-Host "OK  ($Python)"

# ---- 3. packages (only inside ClassNotes\.venv) ----------------------------------------------
Say "3/4  Installing the app's packages (about 250 MB, only the first time)..."
$Venv = Join-Path $Target ".venv"
if (-not (Test-Path -LiteralPath (Join-Path $Venv "Scripts\python.exe"))) {
    & $Python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Fail "Could not make the app's Python folder ($Venv)." }
}
$VPy  = Join-Path $Venv "Scripts\python.exe"
$VPyw = Join-Path $Venv "Scripts\pythonw.exe"
& $VPy -m pip install --quiet --upgrade pip
& $VPy -m pip install --quiet -r (Join-Path $Target "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "Installing the packages failed (see the messages above). Check the internet connection and run this again." }
Write-Host "OK"

# ---- 4. shortcuts ----------------------------------------------------------------------------
Say "4/4  Adding Class Notes to the Start menu and the desktop..."
$shell = New-Object -ComObject WScript.Shell
foreach ($path in $StartLnk, $DeskLnk) {
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath = $VPyw
    $lnk.Arguments = "-X utf8 `"$(Join-Path $Target 'app.py')`""
    $lnk.WorkingDirectory = $Target
    $lnk.IconLocation = (Join-Path $Target "icon.ico")
    $lnk.Description = "Record your classes and get study notes"
    $lnk.Save()
}
Write-Host "OK"

if ($NoStart) { Say "Done! Installed in $Target."; exit 0 }
Say "Done! Class Notes is opening. Next time, open it from the Start menu or the desktop."
Write-Host "The first recording also downloads the speech-to-text model once (about 500 MB)."
Write-Host "If Windows asks whether Class Notes may use the microphone, click Allow."
Start-Process -FilePath $VPyw -ArgumentList "-X utf8 `"$(Join-Path $Target 'app.py')`"" -WorkingDirectory $Target
Start-Sleep -Seconds 2
