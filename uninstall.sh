#!/bin/bash

# Voice-to-Text Uninstaller (Linux and macOS)

INSTALL_DIR="$HOME/.local/share/voice-to-text"
CONFIG_DIR="$HOME/.config/voice-to-text"
BIN_DIR="$HOME/.local/bin"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

info() { echo -e "[INFO] $1"; }
success() { echo -e "${GREEN}[OK]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }

# Detect platform
IS_MACOS=false
if [[ "$(uname)" == "Darwin" ]]; then
    IS_MACOS=true
fi

echo ""
echo "Voice-to-Text Uninstaller"
echo "========================="
echo ""

read -p "This will remove Voice-to-Text. Continue? [y/N] " -n 1 -r
echo ""
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Cancelled."
    exit 0
fi

# Stop daemon
info "Stopping daemon..."
pkill -f "voice-to-text-daemon" 2>/dev/null || true
success "Daemon stopped"

# Remove autostart
info "Removing autostart..."
if $IS_MACOS; then
    launchctl unload "$HOME/Library/LaunchAgents/com.voice-to-text.daemon.plist" 2>/dev/null || true
    rm -f "$HOME/Library/LaunchAgents/com.voice-to-text.daemon.plist"
else
    rm -f "$HOME/.config/autostart/voice-to-text.desktop"
fi
success "Autostart removed"

# Remove control scripts
info "Removing control scripts..."
rm -f "$BIN_DIR/vtt-start"
rm -f "$BIN_DIR/vtt-stop"
rm -f "$BIN_DIR/vtt-status"
rm -f "$BIN_DIR/vtt-logs"
success "Control scripts removed"

# Ask about config
read -p "Remove configuration? [y/N] " -n 1 -r
echo ""
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -rf "$CONFIG_DIR"
    success "Configuration removed"
else
    info "Configuration kept at $CONFIG_DIR"
fi

# Ask about recordings
if [ -d "$INSTALL_DIR/recordings" ] && [ "$(ls -A $INSTALL_DIR/recordings 2>/dev/null)" ]; then
    read -p "Remove recordings and transcripts? [y/N] " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf "$INSTALL_DIR/recordings"
        rm -rf "$INSTALL_DIR/transcripts"
        success "Recordings removed"
    else
        info "Recordings kept at $INSTALL_DIR/recordings"
    fi
fi

# Remove installation directory (includes whisper.cpp)
read -p "Remove whisper.cpp and models (~500MB)? [y/N] " -n 1 -r
echo ""
if [[ $REPLY =~ ^[Yy]$ ]]; then
    rm -rf "$INSTALL_DIR"
    success "Installation directory removed"
else
    # Just remove daemon, keep whisper
    rm -f "$INSTALL_DIR/voice-to-text-daemon"
    rm -f "$INSTALL_DIR/test-overlay.py"
    rm -f "$INSTALL_DIR/test-keyboard.py"
    rm -f "$INSTALL_DIR/daemon.log"
    info "Kept whisper.cpp at $INSTALL_DIR/whisper.cpp"
fi

# Remove lock file
rm -f /tmp/voice-to-text-daemon.lock

echo ""
success "Voice-to-Text uninstalled"
echo ""
