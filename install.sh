#!/bin/bash
set -e

# Voice-to-Text Installer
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
echo "║       Voice-to-Text Installer            ║"
echo "║   Local speech recognition for Linux     ║"
echo "╚══════════════════════════════════════════╝"
echo ""

# Check for required system tools
info "Checking system requirements..."

check_command() {
    if ! command -v "$1" &> /dev/null; then
        return 1
    fi
    return 0
}

MISSING_DEPS=()

# Check for package manager
if check_command apt-get; then
    PKG_MANAGER="apt"
elif check_command dnf; then
    PKG_MANAGER="dnf"
elif check_command pacman; then
    PKG_MANAGER="pacman"
else
    error "Unsupported package manager. Please install dependencies manually."
fi

# Check Python
if ! check_command python3; then
    MISSING_DEPS+=("python3")
fi

# Check pip
if ! python3 -m pip --version &> /dev/null; then
    MISSING_DEPS+=("python3-pip")
fi

# Check git
if ! check_command git; then
    MISSING_DEPS+=("git")
fi

# Check build tools
if ! check_command make; then
    MISSING_DEPS+=("make")
fi

if ! check_command g++; then
    MISSING_DEPS+=("g++")
fi

# Check for GTK3 Python bindings
if ! /usr/bin/python3 -c "import gi; gi.require_version('Gtk', '3.0')" &> /dev/null; then
    if [ "$PKG_MANAGER" = "apt" ]; then
        MISSING_DEPS+=("python3-gi" "gir1.2-gtk-3.0")
    elif [ "$PKG_MANAGER" = "dnf" ]; then
        MISSING_DEPS+=("python3-gobject" "gtk3")
    elif [ "$PKG_MANAGER" = "pacman" ]; then
        MISSING_DEPS+=("python-gobject" "gtk3")
    fi
fi

# Check for audio tools
if ! check_command pw-record; then
    if [ "$PKG_MANAGER" = "apt" ]; then
        MISSING_DEPS+=("pipewire-audio-client-libraries")
    elif [ "$PKG_MANAGER" = "dnf" ]; then
        MISSING_DEPS+=("pipewire-utils")
    elif [ "$PKG_MANAGER" = "pacman" ]; then
        MISSING_DEPS+=("pipewire")
    fi
fi

if ! check_command xclip; then
    MISSING_DEPS+=("xclip")
fi

if ! check_command xdotool; then
    MISSING_DEPS+=("xdotool")
fi

# Install missing dependencies
if [ ${#MISSING_DEPS[@]} -gt 0 ]; then
    warn "Missing dependencies: ${MISSING_DEPS[*]}"
    info "Installing system dependencies (requires sudo)..."

    case $PKG_MANAGER in
        apt)
            sudo apt-get update
            sudo apt-get install -y "${MISSING_DEPS[@]}"
            ;;
        dnf)
            sudo dnf install -y "${MISSING_DEPS[@]}"
            ;;
        pacman)
            sudo pacman -S --noconfirm "${MISSING_DEPS[@]}"
            ;;
    esac
    success "System dependencies installed"
else
    success "All system dependencies present"
fi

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

info "Building whisper.cpp (this may take a few minutes)..."
cd "$INSTALL_DIR/whisper.cpp"
make clean &> /dev/null || true
make -j$(nproc) 2>&1 | tail -5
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

# Install Python dependencies
info "Installing Python dependencies..."
/usr/bin/python3 -m pip install --user pynput 2>&1 | tail -3
success "Python dependencies installed"

# Copy daemon script
info "Installing daemon..."
cp "$SCRIPT_DIR/scripts/daemon.py" "$INSTALL_DIR/voice-to-text-daemon"
chmod +x "$INSTALL_DIR/voice-to-text-daemon"

# Update paths in daemon
sed -i "s|INSTALL_DIR|$INSTALL_DIR|g" "$INSTALL_DIR/voice-to-text-daemon"
sed -i "s|ggml-base.en.bin|ggml-${MODEL}.bin|g" "$INSTALL_DIR/voice-to-text-daemon"

# Check if whisper-cli exists at expected path, if not try alternate
if [ ! -f "$INSTALL_DIR/whisper.cpp/build/bin/whisper-cli" ]; then
    if [ -f "$INSTALL_DIR/whisper.cpp/main" ]; then
        sed -i "s|whisper.cpp/build/bin/whisper-cli|whisper.cpp/main|" "$INSTALL_DIR/voice-to-text-daemon"
    elif [ -f "$INSTALL_DIR/whisper.cpp/build/bin/main" ]; then
        sed -i "s|whisper-cli|main|" "$INSTALL_DIR/voice-to-text-daemon"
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

nohup /usr/bin/python3 "$DAEMON" > "$INSTALL_DIR/daemon.log" 2>&1 &
echo "Voice-to-Text started (PID: $!)"
echo "Hold Ctrl+Alt+Space to record"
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

# Create autostart entry
info "Setting up autostart..."
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/voice-to-text.desktop" << EOF
[Desktop Entry]
Type=Application
Name=Voice to Text
Comment=Hold-to-record voice transcription
Exec=/usr/bin/python3 $INSTALL_DIR/voice-to-text-daemon
Terminal=false
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
EOF
success "Autostart configured"

# Add ~/.local/bin to PATH if needed
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    warn "$HOME/.local/bin is not in PATH"
    info "Add this to your ~/.bashrc or ~/.zshrc:"
    echo '    export PATH="$HOME/.local/bin:$PATH"'
    echo ""
fi

# Start the daemon
info "Starting daemon..."
"$BIN_DIR/vtt-start"

echo ""
echo "╔══════════════════════════════════════════╗"
echo "║         Installation Complete!           ║"
echo "╚══════════════════════════════════════════╝"
echo ""
echo "Usage:"
echo "  Hold Ctrl+Alt+Space to record"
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
