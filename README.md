# Voice-to-Text

A local, privacy-focused voice transcription tool for **Linux**, **macOS**, and **Windows**. Hold a hotkey to record, release to transcribe. All processing happens on your machine using [whisper.cpp](https://github.com/ggerganov/whisper.cpp).

![Demo](assets/demo.gif)

## Features

- **Hold-to-record**: Hold the hotkey to record, release to transcribe
  - Linux/Windows: `Ctrl+Alt+Space`
  - macOS: `Cmd+Alt+Space`
- **Visual feedback**: Circular overlay with real-time audio level visualization
- **Fast local processing**: Uses whisper.cpp for CPU-based transcription
- **Privacy-first**: All audio stays on your machine
- **Auto-clipboard**: Transcribed text is automatically copied to clipboard
- **Autostart**: Runs automatically on login

## Requirements

### Linux
- X11 desktop (GNOME, KDE, XFCE, etc.)
- PipeWire or PulseAudio
- Python 3.8+
- ~500MB disk space

### macOS
- macOS 10.15+ (Catalina or later)
- Homebrew (will be installed if missing)
- Python 3.8+
- ~500MB disk space
- Accessibility permissions for keyboard monitoring

### Windows
- Windows 10 or later
- Python 3.8+ (from python.org)
- Git (from git-scm.com)
- Visual Studio Build Tools (for compiling whisper.cpp)
- ~500MB disk space

## Quick Install

### Linux

```bash
git clone https://github.com/gmaniac/voice-to-text.git
cd voice-to-text
./install.sh
```

### macOS

```bash
git clone https://github.com/gmaniac/voice-to-text.git
cd voice-to-text
./install-macos.sh
```

**Note:** On macOS, you'll need to grant accessibility permissions when prompted. Go to **System Preferences → Security & Privacy → Privacy → Accessibility** and enable your terminal app and Python.

### Windows

```powershell
git clone https://github.com/gmaniac/voice-to-text.git
cd voice-to-text
.\install-windows.ps1
```

**Note:** You may need to run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` first to allow running PowerShell scripts.

The installer will:
1. Install system dependencies
2. Build whisper.cpp from source
3. Download the whisper model (~142MB)
4. Install Python dependencies
5. Set up the daemon and autostart

## Usage

After installation, the daemon starts automatically. You can also control it manually:

```bash
# Start the daemon
vtt-start

# Stop the daemon
vtt-stop

# Check status
vtt-status

# View logs
vtt-logs
```

### Recording

1. **Hold** the hotkey (`Ctrl+Alt+Space` on Linux/Windows, `Cmd+Alt+Space` on macOS) - overlay appears, recording starts
2. **Speak** - watch the audio visualization respond
3. **Release** - overlay shows processing spinner
4. **Done** - text is copied to clipboard, notification shown

### Customization

Edit `~/.config/voice-to-text/config.sh`:

```bash
# Whisper model (tiny, base, small, medium, large)
VTT_MODEL="base.en"

# Hotkey (requires restart)
VTT_HOTKEY="ctrl+alt+space"

# Language (use .en models for English-only, faster)
VTT_LANGUAGE="en"
```

## Models

| Model | Size | Speed | Accuracy | Best for |
|-------|------|-------|----------|----------|
| tiny.en | 75MB | Fastest | Good | Quick notes, low-power devices |
| base.en | 142MB | Fast | Better | **Default** - good balance |
| small.en | 466MB | Medium | Great | When accuracy matters |
| medium.en | 1.5GB | Slow | Excellent | Professional transcription |

To change models:

```bash
# Download a different model
~/.local/share/voice-to-text/whisper.cpp/models/download-ggml-model.sh small.en

# Update config
echo 'VTT_MODEL="small.en"' >> ~/.config/voice-to-text/config.sh

# Restart daemon
vtt-stop && vtt-start
```

## Troubleshooting

### Daemon won't start

```bash
# Check if already running
pgrep -af voice-to-text

# Kill existing and restart
vtt-stop
vtt-start

# Check logs for errors
vtt-logs
```

### No audio detected

**Linux:**
```bash
# Test microphone
pw-record --rate 16000 test.wav
# Speak, then Ctrl+C
# Play back
pw-play test.wav

# Check default source
pactl get-default-source
```

**macOS:**
```bash
# Test microphone
sox -d -r 16000 -c 1 test.wav
# Speak, then Ctrl+C
# Play back
afplay test.wav

# Check microphone permissions
# System Preferences → Security & Privacy → Privacy → Microphone
```

**Windows:**
```powershell
# Check microphone in Settings → Privacy → Microphone
# Make sure apps can access your microphone

# Test with Voice Recorder app or:
python -c "import sounddevice as sd; print(sd.query_devices())"
```

### Overlay doesn't appear

```bash
# Test overlay separately
~/.local/share/voice-to-text/test-overlay.py
```

### Hotkey not working

```bash
# Test keyboard detection
~/.local/share/voice-to-text/test-keyboard.py
```

**macOS only:** If hotkeys aren't detected, check accessibility permissions:
1. Go to **System Preferences → Security & Privacy → Privacy → Accessibility**
2. Make sure your terminal app (Terminal, iTerm2, etc.) is enabled
3. If using a Python from Homebrew, add `/usr/local/bin/python3` or the relevant Python path

## Uninstall

**Linux/macOS:**
```bash
cd voice-to-text
./uninstall.sh
```

**Windows:**
```powershell
cd voice-to-text
.\uninstall-windows.ps1
```

## Project Structure

```
voice-to-text/
├── install.sh            # Linux installer
├── install-macos.sh      # macOS installer
├── install-windows.ps1   # Windows installer
├── uninstall.sh          # Linux/macOS uninstaller
├── uninstall-windows.ps1 # Windows uninstaller
├── README.md             # This file
├── LICENSE               # MIT License
├── scripts/
│   ├── daemon.py         # Main daemon (cross-platform)
│   ├── test-overlay.py   # Overlay test
│   └── test-keyboard.py  # Keyboard test
└── assets/
    └── demo.gif          # Demo animation
```

## How It Works

1. **Keyboard listener** (pynput) monitors for the hotkey combination
2. **Recording** captures audio at 16kHz mono
   - Linux: `pw-record` (PipeWire)
   - macOS: `sox` (SoX audio toolkit)
   - Windows: `sounddevice` (Python library)
3. **Visualization** reads the WAV file in real-time to display audio levels
   - Linux: GTK3/Cairo overlay
   - macOS: AppKit/PyObjC overlay
   - Windows: tkinter overlay
4. **Transcription** (whisper.cpp) processes the audio locally
5. **Clipboard** copies the result
   - Linux: `xclip`
   - macOS: `pbcopy`
   - Windows: `clip.exe`

## Contributing

Pull requests welcome! Some ideas:
- [ ] Wayland support (need different keyboard listener)
- [ ] Custom hotkey configuration UI
- [ ] System tray icon
- [ ] Multiple language support
- [ ] Audio device selection
- [ ] GPU acceleration for whisper.cpp

## License

MIT License - see [LICENSE](LICENSE)

## Acknowledgments

- [whisper.cpp](https://github.com/ggerganov/whisper.cpp) - Fast C++ inference
- [OpenAI Whisper](https://github.com/openai/whisper) - The original model
- [pynput](https://github.com/moses-palmer/pynput) - Keyboard monitoring
