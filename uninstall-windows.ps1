# Voice-to-Text Windows Uninstaller

$ErrorActionPreference = "Stop"

$InstallDir = "$env:LOCALAPPDATA\voice-to-text"
$ConfigDir = "$env:APPDATA\voice-to-text"
$BinDir = "$env:LOCALAPPDATA\Microsoft\WindowsApps"

function Write-Info { param($msg) Write-Host "[INFO] $msg" -ForegroundColor Blue }
function Write-Success { param($msg) Write-Host "[OK] $msg" -ForegroundColor Green }
function Write-Warn { param($msg) Write-Host "[WARN] $msg" -ForegroundColor Yellow }

Write-Host ""
Write-Host "Voice-to-Text Uninstaller"
Write-Host "========================="
Write-Host ""

$response = Read-Host "This will remove Voice-to-Text. Continue? (y/N)"
if ($response -ne "y" -and $response -ne "Y") {
    Write-Host "Cancelled."
    exit 0
}

# Stop daemon
Write-Info "Stopping daemon..."
taskkill /FI "WINDOWTITLE eq Voice-to-Text" /F 2>$null
Write-Success "Daemon stopped"

# Remove autostart
Write-Info "Removing autostart..."
$startupFolder = [Environment]::GetFolderPath("Startup")
$shortcutPath = "$startupFolder\Voice-to-Text.lnk"
if (Test-Path $shortcutPath) {
    Remove-Item $shortcutPath -Force
}
Write-Success "Autostart removed"

# Remove control scripts
Write-Info "Removing control scripts..."
Remove-Item "$BinDir\vtt-start.cmd" -Force -ErrorAction SilentlyContinue
Remove-Item "$BinDir\vtt-stop.cmd" -Force -ErrorAction SilentlyContinue
Remove-Item "$BinDir\vtt-status.cmd" -Force -ErrorAction SilentlyContinue
Write-Success "Control scripts removed"

# Ask about config
$response = Read-Host "Remove configuration? (y/N)"
if ($response -eq "y" -or $response -eq "Y") {
    Remove-Item $ConfigDir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Success "Configuration removed"
} else {
    Write-Info "Configuration kept at $ConfigDir"
}

# Ask about recordings
if (Test-Path "$InstallDir\recordings") {
    $files = Get-ChildItem "$InstallDir\recordings" -ErrorAction SilentlyContinue
    if ($files.Count -gt 0) {
        $response = Read-Host "Remove recordings and transcripts? (y/N)"
        if ($response -eq "y" -or $response -eq "Y") {
            Remove-Item "$InstallDir\recordings" -Recurse -Force -ErrorAction SilentlyContinue
            Remove-Item "$InstallDir\transcripts" -Recurse -Force -ErrorAction SilentlyContinue
            Write-Success "Recordings removed"
        } else {
            Write-Info "Recordings kept at $InstallDir\recordings"
        }
    }
}

# Ask about whisper.cpp
$response = Read-Host "Remove whisper.cpp and models (~500MB)? (y/N)"
if ($response -eq "y" -or $response -eq "Y") {
    Remove-Item $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Success "Installation directory removed"
} else {
    # Just remove daemon, keep whisper
    Remove-Item "$InstallDir\voice-to-text-daemon.py" -Force -ErrorAction SilentlyContinue
    Remove-Item "$InstallDir\vtt-*.bat" -Force -ErrorAction SilentlyContinue
    Write-Info "Kept whisper.cpp at $InstallDir\whisper.cpp"
}

Write-Host ""
Write-Success "Voice-to-Text uninstalled"
Write-Host ""
