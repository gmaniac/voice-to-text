#!/bin/bash
set -e

# Voice-to-Text macOS Installer
# Installs whisper.cpp, Python dependencies, and the daemon

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$HOME/.local/share/voice-to-text"
CONFIG_DIR="$HOME/.config/voice-to-text"
BIN_DIR="$HOME/.local/bin"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

info() { echo -e "${BLUE}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[OK]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

# Default configuration
MODEL="${VTT_MODEL:-base.en}"

echo ""
echo "╔══════════════════════════════════════════╗"
echo "║     Voice-to-Text macOS Installer        ║"
echo "║   Local speech recognition for macOS     ║"
echo "╚══════════════════════════════════════════╝"
echo ""

# Check for macOS
if [[ "$(uname)" != "Darwin" ]]; then
    error "This script is for macOS only. Use install.sh for Linux."
fi

# Check for Homebrew
info "Checking for Homebrew..."
if ! command -v brew &> /dev/null; then
    warn "Homebrew not found. Installing..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    success "Homebrew installed"
else
    success "Homebrew found"
fi

# Install dependencies
info "Installing system dependencies..."
brew install sox git make 2>/dev/null || true
success "System dependencies installed"

# Install Python dependencies
info "Installing Python dependencies..."
pip3 install --user pynput pyobjc-framework-Cocoa 2>&1 | tail -3
success "Python dependencies installed"

# Create directories
info "Creating directories..."
mkdir -p "$INSTALL_DIR"
mkdir -p "$CONFIG_DIR"
mkdir -p "$BIN_DIR"
mkdir -p "$INSTALL_DIR/recordings"
mkdir -p "$INSTALL_DIR/transcripts"
success "Directories created"

# Clone and build whisper.cpp
if [ ! -d "$INSTALL_DIR/whisper.cpp" ]; then
    info "Cloning whisper.cpp..."
    git clone https://github.com/ggerganov/whisper.cpp.git "$INSTALL_DIR/whisper.cpp"
    success "whisper.cpp cloned"
else
    info "whisper.cpp already exists, updating..."
    cd "$INSTALL_DIR/whisper.cpp"
    git pull || warn "Could not update whisper.cpp"
fi

info "Building whisper.cpp..."
cd "$INSTALL_DIR/whisper.cpp"
make clean &> /dev/null || true
make -j$(sysctl -n hw.ncpu) 2>&1 | tail -5
success "whisper.cpp built"

# Download model
MODEL_FILE="$INSTALL_DIR/whisper.cpp/models/ggml-${MODEL}.bin"
if [ ! -f "$MODEL_FILE" ]; then
    info "Downloading whisper model: $MODEL (~142MB)..."
    cd "$INSTALL_DIR/whisper.cpp/models"
    bash download-ggml-model.sh "$MODEL" 2>&1 | tail -3
    success "Model downloaded"
else
    success "Model already exists: $MODEL"
fi

# Copy daemon script
info "Installing daemon..."
cp "$SCRIPT_DIR/scripts/daemon.py" "$INSTALL_DIR/voice-to-text-daemon"
chmod +x "$INSTALL_DIR/voice-to-text-daemon"

# Update paths in daemon
sed -i '' "s|INSTALL_DIR|$INSTALL_DIR|g" "$INSTALL_DIR/voice-to-text-daemon"
sed -i '' "s|ggml-base.en.bin|ggml-${MODEL}.bin|g" "$INSTALL_DIR/voice-to-text-daemon"

# Check if whisper-cli exists at expected path, if not try alternate
if [ ! -f "$INSTALL_DIR/whisper.cpp/build/bin/whisper-cli" ]; then
    if [ -f "$INSTALL_DIR/whisper.cpp/main" ]; then
        sed -i '' "s|whisper.cpp/build/bin/whisper-cli|whisper.cpp/main|" "$INSTALL_DIR/voice-to-text-daemon"
    elif [ -f "$INSTALL_DIR/whisper.cpp/build/bin/main" ]; then
        sed -i '' "s|whisper-cli|main|" "$INSTALL_DIR/voice-to-text-daemon"
    fi
fi

success "Daemon installed"

# Copy test scripts
if [ -f "$SCRIPT_DIR/scripts/test-overlay.py" ]; then
    cp "$SCRIPT_DIR/scripts/test-overlay.py" "$INSTALL_DIR/"
    chmod +x "$INSTALL_DIR/test-overlay.py"
fi

if [ -f "$SCRIPT_DIR/scripts/test-keyboard.py" ]; then
    cp "$SCRIPT_DIR/scripts/test-keyboard.py" "$INSTALL_DIR/"
    chmod +x "$INSTALL_DIR/test-keyboard.py"
fi

# Create control scripts
info "Creating control scripts..."

# Start script
cat > "$BIN_DIR/vtt-start" << 'EOF'
#!/bin/bash
INSTALL_DIR="$HOME/.local/share/voice-to-text"
DAEMON="$INSTALL_DIR/voice-to-text-daemon"

if pgrep -f "voice-to-text-daemon" > /dev/null; then
    echo "Voice-to-Text is already running"
    exit 0
fi

if [ ! -f "$DAEMON" ]; then
    echo "Daemon not found. Please run the installer."
    exit 1
fi

nohup python3 "$DAEMON" > "$INSTALL_DIR/daemon.log" 2>&1 &
echo "Voice-to-Text started (PID: $!)"
echo "Hold Cmd+Alt+Space to record"
EOF
chmod +x "$BIN_DIR/vtt-start"

# Stop script
cat > "$BIN_DIR/vtt-stop" << 'EOF'
#!/bin/bash
if pkill -f "voice-to-text-daemon"; then
    echo "Voice-to-Text stopped"
else
    echo "Voice-to-Text was not running"
fi
EOF
chmod +x "$BIN_DIR/vtt-stop"

# Status script
cat > "$BIN_DIR/vtt-status" << 'EOF'
#!/bin/bash
if pgrep -f "voice-to-text-daemon" > /dev/null; then
    PID=$(pgrep -f "voice-to-text-daemon" | head -1)
    echo "Voice-to-Text is running (PID: $PID)"
else
    echo "Voice-to-Text is not running"
fi
EOF
chmod +x "$BIN_DIR/vtt-status"

# Logs script
cat > "$BIN_DIR/vtt-logs" << 'EOF'
#!/bin/bash
INSTALL_DIR="$HOME/.local/share/voice-to-text"
if [ -f "$INSTALL_DIR/daemon.log" ]; then
    tail -f "$INSTALL_DIR/daemon.log"
else
    echo "No log file found"
fi
EOF
chmod +x "$BIN_DIR/vtt-logs"

success "Control scripts created"

# Create config file
if [ ! -f "$CONFIG_DIR/config.sh" ]; then
    info "Creating config file..."
    cat > "$CONFIG_DIR/config.sh" << EOF
# Voice-to-Text Configuration

# Whisper model (tiny.en, base.en, small.en, medium.en, large)
VTT_MODEL="$MODEL"

# Language
VTT_LANGUAGE="en"
EOF
    success "Config file created"
fi

# Create LaunchAgent for autostart
info "Setting up autostart..."
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$HOME/Library/LaunchAgents/com.voice-to-text.daemon.plist" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.voice-to-text.daemon</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>$INSTALL_DIR/voice-to-text-daemon</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>
    <key>StandardOutPath</key>
    <string>$INSTALL_DIR/daemon.log</string>
    <key>StandardErrorPath</key>
    <string>$INSTALL_DIR/daemon.log</string>
</dict>
</plist>
EOF
success "Autostart configured"

# Add ~/.local/bin to PATH if needed
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    warn "$HOME/.local/bin is not in PATH"
    info "Add this to your ~/.zshrc or ~/.bash_profile:"
    echo '    export PATH="$HOME/.local/bin:$PATH"'
    echo ""
fi

# Grant accessibility permissions reminder
echo ""
warn "IMPORTANT: macOS Accessibility Permissions Required"
echo "  Voice-to-Text needs accessibility permissions to detect keyboard shortcuts."
echo "  When you first run it, macOS will prompt you to grant access."
echo "  Go to: System Preferences → Security & Privacy → Privacy → Accessibility"
echo "  Add and enable Terminal (or your terminal app) and Python."
echo ""

# Start the daemon
info "Starting daemon..."
"$BIN_DIR/vtt-start"

echo ""
echo "╔══════════════════════════════════════════╗"
echo "║         Installation Complete!           ║"
echo "╚══════════════════════════════════════════╝"
echo ""
echo "Usage:"
echo "  Hold Cmd+Alt+Space to record"
echo "  Release to transcribe"
echo "  Text is copied to clipboard"
echo ""
echo "Commands:"
echo "  vtt-start   - Start the daemon"
echo "  vtt-stop    - Stop the daemon"
echo "  vtt-status  - Check if running"
echo "  vtt-logs    - View logs"
echo ""
echo "Config: $CONFIG_DIR/config.sh"
echo "Logs:   $INSTALL_DIR/daemon.log"
echo ""
