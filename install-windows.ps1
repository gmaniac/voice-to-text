# Voice-to-Text Windows Installer
# Requires: PowerShell 5.1+, Git, Python 3.8+, Visual Studio Build Tools

$ErrorActionPreference = "Stop"

# Configuration
$InstallDir = "$env:LOCALAPPDATA\voice-to-text"
$ConfigDir = "$env:APPDATA\voice-to-text"
$BinDir = "$env:LOCALAPPDATA\Microsoft\WindowsApps"
$Model = if ($env:VTT_MODEL) { $env:VTT_MODEL } else { "base.en" }

# Colors
function Write-Info { param($msg) Write-Host "[INFO] $msg" -ForegroundColor Blue }
function Write-Success { param($msg) Write-Host "[OK] $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "[WARN] $msg" -ForegroundColor Yellow }
function Write-Err { param($msg) Write-Host "[ERROR] $msg" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "     Voice-to-Text Windows Installer       " -ForegroundColor Cyan
Write-Host "   Local speech recognition for Windows    " -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# Check for Windows
if ($env:OS -ne "Windows_NT") {
    Write-Err "This script is for Windows only. Use install.sh for Linux or install-macos.sh for macOS."
}

# Check for Python
Write-Info "Checking for Python..."
try {
    $pythonVersion = python --version 2>&1
    if ($pythonVersion -match "Python 3\.([8-9]|[1-9][0-9])") {
        Write-Success "Found $pythonVersion"
    } else {
        Write-Err "Python 3.8+ required. Found: $pythonVersion"
    }
} catch {
    Write-Err "Python not found. Please install Python 3.8+ from https://python.org"
}

# Check for Git
Write-Info "Checking for Git..."
try {
    $gitVersion = git --version 2>&1
    Write-Success "Found $gitVersion"
} catch {
    Write-Err "Git not found. Please install Git from https://git-scm.com"
}

# Check for Visual Studio Build Tools (needed for whisper.cpp)
Write-Info "Checking for build tools..."
$hasVSBuild = $false
$cmakePath = Get-Command cmake -ErrorAction SilentlyContinue
if ($cmakePath) {
    Write-Success "Found CMake"
    $hasVSBuild = $true
} else {
    Write-Warn "CMake not found. whisper.cpp may need manual building."
    Write-Info "Install Visual Studio Build Tools from: https://visualstudio.microsoft.com/visual-cpp-build-tools/"
}

# Create directories
Write-Info "Creating directories..."
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
New-Item -ItemType Directory -Force -Path $ConfigDir | Out-Null
New-Item -ItemType Directory -Force -Path "$InstallDir\recordings" | Out-Null
New-Item -ItemType Directory -Force -Path "$InstallDir\transcripts" | Out-Null
Write-Success "Directories created"

# Install Python dependencies
Write-Info "Installing Python dependencies..."
python -m pip install --user pynput sounddevice numpy --quiet
Write-Success "Python dependencies installed"

# Clone and build whisper.cpp
if (-not (Test-Path "$InstallDir\whisper.cpp")) {
    Write-Info "Cloning whisper.cpp..."
    git clone https://github.com/ggerganov/whisper.cpp.git "$InstallDir\whisper.cpp"
    Write-Success "whisper.cpp cloned"
} else {
    Write-Info "whisper.cpp already exists, updating..."
    Push-Location "$InstallDir\whisper.cpp"
    git pull 2>&1 | Out-Null
    Pop-Location
}

# Build whisper.cpp
Write-Info "Building whisper.cpp..."
Push-Location "$InstallDir\whisper.cpp"
if ($hasVSBuild) {
    # Try CMake build
    if (-not (Test-Path "build")) {
        New-Item -ItemType Directory -Force -Path "build" | Out-Null
    }
    Push-Location "build"
    cmake .. 2>&1 | Select-Object -Last 5
    cmake --build . --config Release 2>&1 | Select-Object -Last 5
    Pop-Location

    # Check for built binary
    $whisperBin = "$InstallDir\whisper.cpp\build\bin\Release\whisper-cli.exe"
    if (-not (Test-Path $whisperBin)) {
        $whisperBin = "$InstallDir\whisper.cpp\build\bin\Release\main.exe"
    }
    if (-not (Test-Path $whisperBin)) {
        Write-Warn "Build may have failed. You may need to build manually."
    } else {
        Write-Success "whisper.cpp built"
    }
} else {
    Write-Warn "Skipping build - no CMake. Download pre-built binaries from:"
    Write-Info "  https://github.com/ggerganov/whisper.cpp/releases"
}
Pop-Location

# Download model
$modelFile = "$InstallDir\whisper.cpp\models\ggml-$Model.bin"
if (-not (Test-Path $modelFile)) {
    Write-Info "Downloading whisper model: $Model (~142MB)..."
    New-Item -ItemType Directory -Force -Path "$InstallDir\whisper.cpp\models" | Out-Null
    $modelUrl = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-$Model.bin"
    try {
        Invoke-WebRequest -Uri $modelUrl -OutFile $modelFile -UseBasicParsing
        Write-Success "Model downloaded"
    } catch {
        Write-Warn "Could not download model. Please download manually from:"
        Write-Info "  $modelUrl"
    }
} else {
    Write-Success "Model already exists: $Model"
}

# Copy daemon script
Write-Info "Installing daemon..."
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Copy-Item "$ScriptDir\scripts\daemon.py" "$InstallDir\voice-to-text-daemon.py" -Force

# Update paths in daemon
$daemonContent = Get-Content "$InstallDir\voice-to-text-daemon.py" -Raw
$daemonContent = $daemonContent -replace "INSTALL_DIR", $InstallDir.Replace("\", "/")
$daemonContent = $daemonContent -replace "ggml-base.en.bin", "ggml-$Model.bin"

# Check for whisper binary location
$whisperBinPath = "whisper.cpp/build/bin/Release/whisper-cli.exe"
if (Test-Path "$InstallDir/whisper.cpp/build/bin/Release/main.exe") {
    $whisperBinPath = "whisper.cpp/build/bin/Release/main.exe"
}
$daemonContent = $daemonContent -replace "whisper.cpp/build/bin/whisper-cli", $whisperBinPath.Replace(".exe", "")

Set-Content "$InstallDir\voice-to-text-daemon.py" $daemonContent
Write-Success "Daemon installed"

# Create batch scripts
Write-Info "Creating control scripts..."

# Start script
@"
@echo off
set INSTALL_DIR=%LOCALAPPDATA%\voice-to-text
set DAEMON=%INSTALL_DIR%\voice-to-text-daemon.py

:: Check if already running
tasklist /FI "WINDOWTITLE eq Voice-to-Text" 2>NUL | find /I "python" >NUL
if %ERRORLEVEL% EQU 0 (
    echo Voice-to-Text is already running
    exit /b 0
)

if not exist "%DAEMON%" (
    echo Daemon not found. Please run the installer.
    exit /b 1
)

start "Voice-to-Text" /MIN python "%DAEMON%"
echo Voice-to-Text started
echo Hold Ctrl+Alt+Space to record
"@ | Set-Content "$InstallDir\vtt-start.bat"

# Stop script
@"
@echo off
taskkill /FI "WINDOWTITLE eq Voice-to-Text" /F 2>NUL
if %ERRORLEVEL% EQU 0 (
    echo Voice-to-Text stopped
) else (
    echo Voice-to-Text was not running
)
"@ | Set-Content "$InstallDir\vtt-stop.bat"

# Status script
@"
@echo off
tasklist /FI "WINDOWTITLE eq Voice-to-Text" 2>NUL | find /I "python" >NUL
if %ERRORLEVEL% EQU 0 (
    echo Voice-to-Text is running
) else (
    echo Voice-to-Text is not running
)
"@ | Set-Content "$InstallDir\vtt-status.bat"

# Create shortcuts in WindowsApps (accessible from PATH)
Write-Info "Creating command shortcuts..."
@"
@echo off
call "%LOCALAPPDATA%\voice-to-text\vtt-start.bat" %*
"@ | Set-Content "$BinDir\vtt-start.cmd"

@"
@echo off
call "%LOCALAPPDATA%\voice-to-text\vtt-stop.bat" %*
"@ | Set-Content "$BinDir\vtt-stop.cmd"

@"
@echo off
call "%LOCALAPPDATA%\voice-to-text\vtt-status.bat" %*
"@ | Set-Content "$BinDir\vtt-status.cmd"

Write-Success "Control scripts created"

# Create config file
if (-not (Test-Path "$ConfigDir\config.ps1")) {
    Write-Info "Creating config file..."
    @"
# Voice-to-Text Configuration

# Whisper model (tiny.en, base.en, small.en, medium.en, large)
`$env:VTT_MODEL = "$Model"

# Language
`$env:VTT_LANGUAGE = "en"
"@ | Set-Content "$ConfigDir\config.ps1"
    Write-Success "Config file created"
}

# Create startup shortcut (optional autostart)
Write-Info "Setting up autostart (optional)..."
$startupFolder = [Environment]::GetFolderPath("Startup")
$shortcutPath = "$startupFolder\Voice-to-Text.lnk"

$response = Read-Host "Add Voice-to-Text to startup? (y/N)"
if ($response -eq "y" -or $response -eq "Y") {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = "python"
    $shortcut.Arguments = "`"$InstallDir\voice-to-text-daemon.py`""
    $shortcut.WorkingDirectory = $InstallDir
    $shortcut.WindowStyle = 7  # Minimized
    $shortcut.Save()
    Write-Success "Autostart configured"
} else {
    Write-Info "Skipped autostart setup"
}

# Start the daemon
Write-Info "Starting daemon..."
Start-Process -FilePath "python" -ArgumentList "`"$InstallDir\voice-to-text-daemon.py`"" -WindowStyle Minimized

Write-Host ""
Write-Host "============================================" -ForegroundColor Green
Write-Host "         Installation Complete!            " -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Green
Write-Host ""
Write-Host "Usage:"
Write-Host "  Hold Ctrl+Alt+Space to record"
Write-Host "  Release to transcribe"
Write-Host "  Text is copied to clipboard"
Write-Host ""
Write-Host "Commands:"
Write-Host "  vtt-start   - Start the daemon"
Write-Host "  vtt-stop    - Stop the daemon"
Write-Host "  vtt-status  - Check if running"
Write-Host ""
Write-Host "Config: $ConfigDir\config.ps1"
Write-Host ""
