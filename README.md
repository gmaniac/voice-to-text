# Voice-to-Text

A local, privacy-focused voice transcription tool for Linux. Hold a hotkey to record, release to transcribe. All processing happens on your machine using [whisper.cpp](https://github.com/ggerganov/whisper.cpp).

![Demo](assets/demo.gif)

## Features

- **Hold-to-record**: Hold `Ctrl+Alt+Space` to record, release to transcribe
- **Visual feedback**: Circular overlay with real-time audio level visualization
- **Fast local processing**: Uses whisper.cpp for CPU-based transcription
- **Privacy-first**: All audio stays on your machine
- **Auto-clipboard**: Transcribed text is automatically copied to clipboard
- **Autostart**: Runs automatically on login

## Requirements

- Linux with X11 (GNOME, KDE, XFCE, etc.)
- PipeWire or PulseAudio
- Python 3.8+
- ~500MB disk space (for whisper model and dependencies)

## Quick Install

```bash
git clone https://github.com/YOUR_USERNAME/voice-to-text.git
cd voice-to-text
./install.sh
```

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

1. **Hold** `Ctrl+Alt+Space` - overlay appears, recording starts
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

```bash
# Test microphone
pw-record --rate 16000 test.wav
# Speak, then Ctrl+C
# Play back
pw-play test.wav

# Check default source
pactl get-default-source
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

## Uninstall

```bash
cd voice-to-text
./uninstall.sh
```

## Project Structure

```
voice-to-text/
├── install.sh          # Main installer
├── uninstall.sh        # Uninstaller
├── README.md           # This file
├── LICENSE             # MIT License
├── scripts/
│   ├── daemon.py       # Main daemon
│   ├── test-overlay.py # Overlay test
│   └── test-keyboard.py# Keyboard test
└── assets/
    └── demo.gif        # Demo animation
```

## How It Works

1. **Keyboard listener** (pynput) monitors for the hotkey combination
2. **Recording** (pw-record) captures audio at 16kHz mono
3. **Visualization** reads the WAV file in real-time to display audio levels
4. **Transcription** (whisper.cpp) processes the audio locally
5. **Clipboard** (xclip) copies the result

## Contributing

Pull requests welcome! Some ideas:
- [ ] Wayland support (need different keyboard listener)
- [ ] Custom hotkey configuration UI
- [ ] System tray icon
- [ ] Multiple language support
- [ ] Audio device selection

## License

MIT License - see [LICENSE](LICENSE)

## Acknowledgments

- [whisper.cpp](https://github.com/ggerganov/whisper.cpp) - Fast C++ inference
- [OpenAI Whisper](https://github.com/openai/whisper) - The original model
- [pynput](https://github.com/moses-palmer/pynput) - Keyboard monitoring
