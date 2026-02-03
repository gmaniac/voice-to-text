#!/usr/bin/env python3
"""
Voice-to-Text Daemon with Hold-to-Record
- Hold Ctrl+Alt+Space to record
- Circular overlay with radial audio visualization
- Processes audio with whisper.cpp on release
"""

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk, GLib

import subprocess
import threading
import time
import os
import signal
import sys
import struct
import math
from pathlib import Path
from datetime import datetime

# Try to import pynput
PYNPUT_AVAILABLE = False
keyboard = None
try:
    from pynput import keyboard
    PYNPUT_AVAILABLE = True
except ImportError as e:
    print(f"pynput not available: {e}", file=sys.stderr)
    sys.exit(1)

# Configuration
# Paths - updated by install.sh
WHISPER_BIN = "INSTALL_DIR/whisper.cpp/build/bin/whisper-cli"
WHISPER_MODEL = "INSTALL_DIR/whisper.cpp/models/ggml-base.en.bin"
RECORDING_DIR = Path("INSTALL_DIR/recordings")
TRANSCRIPT_DIR = Path("INSTALL_DIR/transcripts")

# Ensure directories exist
RECORDING_DIR.mkdir(parents=True, exist_ok=True)
TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

# Key combinations for recording (Ctrl+Alt+Space)
RECORD_COMBOS = [
    {keyboard.Key.ctrl_l, keyboard.Key.alt_l, keyboard.Key.space},
    {keyboard.Key.ctrl_r, keyboard.Key.alt_l, keyboard.Key.space},
    {keyboard.Key.ctrl_l, keyboard.Key.alt_r, keyboard.Key.space},
    {keyboard.Key.ctrl_r, keyboard.Key.alt_r, keyboard.Key.space},
]


class CircularOverlay(Gtk.Window):
    """Circular overlay with microphone icon and radial audio visualization"""

    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)

        self.size = 140  # Diameter of the overlay

        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_can_focus(False)
        self.set_resizable(False)

        # Make window transparent
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.set_app_paintable(True)

        self.set_size_request(self.size, self.size)

        # Drawing area
        self.drawing_area = Gtk.DrawingArea()
        self.drawing_area.set_size_request(self.size, self.size)
        self.drawing_area.connect('draw', self.on_draw)
        self.add(self.drawing_area)

        self.audio_level = 0.0
        self.level_history = [0.0] * 32  # History for radial bars
        self.is_speech = False
        self.state = "idle"  # idle, recording, processing
        self.pulse_phase = 0.0  # For processing animation

        self.connect('draw', self.on_draw_window)

    def on_draw_window(self, widget, cr):
        """Make window background fully transparent"""
        cr.set_source_rgba(0, 0, 0, 0)
        cr.set_operator(0)  # CAIRO_OPERATOR_CLEAR
        cr.paint()
        cr.set_operator(1)  # CAIRO_OPERATOR_OVER
        return False

    def on_draw(self, widget, cr):
        """Draw the circular overlay"""
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        cx, cy = width / 2, height / 2

        # Outer radius for the visualization
        outer_radius = min(width, height) / 2 - 5
        inner_radius = outer_radius - 20
        mic_radius = inner_radius - 8

        # Draw dark circular background
        cr.set_source_rgba(0.08, 0.08, 0.08, 0.95)
        cr.arc(cx, cy, outer_radius, 0, 2 * math.pi)
        cr.fill()

        # Draw dotted circle
        cr.set_source_rgba(0.4, 0.4, 0.4, 0.8)
        cr.set_line_width(1.5)
        dot_radius = inner_radius + 2
        num_dots = 48
        for i in range(num_dots):
            angle = (i / num_dots) * 2 * math.pi - math.pi / 2
            dot_x = cx + dot_radius * math.cos(angle)
            dot_y = cy + dot_radius * math.sin(angle)
            cr.arc(dot_x, dot_y, 1.2, 0, 2 * math.pi)
            cr.fill()

        # Draw radial audio level bars
        if self.state == "recording":
            num_bars = 32
            bar_width = 0.12  # radians

            for i, level in enumerate(self.level_history):
                angle = (i / num_bars) * 2 * math.pi - math.pi / 2

                # Bar height based on level
                bar_height = 4 + level * 18

                # Color: white/gray based on level
                if level > 0.1:
                    alpha = 0.5 + level * 0.5
                    cr.set_source_rgba(1, 1, 1, alpha)
                else:
                    cr.set_source_rgba(0.5, 0.5, 0.5, 0.4)

                # Draw bar as a line from inner_radius outward
                start_r = inner_radius + 5
                end_r = start_r + bar_height

                x1 = cx + start_r * math.cos(angle)
                y1 = cy + start_r * math.sin(angle)
                x2 = cx + end_r * math.cos(angle)
                y2 = cy + end_r * math.sin(angle)

                cr.set_line_width(3)
                cr.set_line_cap(1)  # Round cap
                cr.move_to(x1, y1)
                cr.line_to(x2, y2)
                cr.stroke()

        elif self.state == "processing":
            # Animated spinning arc for processing
            num_segments = 8
            for i in range(num_segments):
                angle = self.pulse_phase + (i / num_segments) * 2 * math.pi
                alpha = 0.2 + 0.6 * ((num_segments - i) / num_segments)
                cr.set_source_rgba(0.4, 0.6, 1.0, alpha)

                arc_start = angle - 0.15
                arc_end = angle + 0.15
                cr.set_line_width(4)
                cr.arc(cx, cy, inner_radius + 10, arc_start, arc_end)
                cr.stroke()

        # Draw microphone icon
        self._draw_microphone(cr, cx, cy, mic_radius * 0.5)

        return True

    def _draw_microphone(self, cr, cx, cy, scale):
        """Draw a microphone icon"""
        # Microphone body (rounded rectangle/capsule)
        mic_width = scale * 0.6
        mic_height = scale * 1.0
        mic_top = cy - mic_height * 0.6

        cr.set_source_rgba(1, 1, 1, 0.95)

        # Rounded top
        cr.arc(cx, mic_top + mic_width/2, mic_width/2, math.pi, 0)
        # Right side
        cr.line_to(cx + mic_width/2, mic_top + mic_height - mic_width/2)
        # Rounded bottom
        cr.arc(cx, mic_top + mic_height - mic_width/2, mic_width/2, 0, math.pi)
        # Left side
        cr.close_path()
        cr.fill()

        # Stand arc
        stand_top = mic_top + mic_height + 3
        stand_radius = mic_width * 0.8
        cr.set_line_width(3)
        cr.arc(cx, mic_top + mic_height * 0.7, stand_radius, 0.2 * math.pi, 0.8 * math.pi)
        cr.stroke()

        # Stand stem
        stem_top = stand_top + stand_radius * 0.5
        stem_bottom = stem_top + scale * 0.3
        cr.set_line_width(3)
        cr.move_to(cx, stem_top)
        cr.line_to(cx, stem_bottom)
        cr.stroke()

        # Stand base
        base_width = scale * 0.5
        cr.move_to(cx - base_width/2, stem_bottom)
        cr.line_to(cx + base_width/2, stem_bottom)
        cr.stroke()

    def update_level(self, level, is_speech):
        """Update audio level display"""
        self.audio_level = level
        self.is_speech = is_speech

        # Shift history and add new level
        self.level_history.pop(0)
        self.level_history.append(level)

        self.drawing_area.queue_draw()

    def set_state(self, state):
        """Set overlay state: idle, recording, processing"""
        self.state = state
        self.drawing_area.queue_draw()

    def animate_processing(self):
        """Animate the processing spinner"""
        if self.state == "processing":
            self.pulse_phase += 0.15
            self.drawing_area.queue_draw()
            return True
        return False

    def position_at_focused_window(self):
        """Position overlay at bottom-center of focused window"""
        try:
            result = subprocess.run(
                ['xdotool', 'getactivewindow', 'getwindowgeometry', '--shell'],
                capture_output=True, text=True, timeout=1
            )

            if result.returncode == 0:
                geom = {}
                for line in result.stdout.strip().split('\n'):
                    if '=' in line:
                        key, val = line.split('=', 1)
                        geom[key] = int(val)

                if all(k in geom for k in ['X', 'Y', 'WIDTH', 'HEIGHT']):
                    x = geom['X'] + (geom['WIDTH'] - self.size) // 2
                    y = geom['Y'] + geom['HEIGHT'] - self.size - 40
                    self.move(x, y)
                    return
        except Exception as e:
            print(f"Position error: {e}", file=sys.stderr)

        # Fallback: center-bottom of screen
        screen = Gdk.Screen.get_default()
        self.move((screen.get_width() - self.size) // 2, screen.get_height() - self.size - 50)

    def show_recording(self):
        """Show the overlay in recording state"""
        self.set_state("recording")
        self.level_history = [0.0] * 32
        self.position_at_focused_window()
        self.show_all()
        self.present()

    def show_processing(self):
        """Show processing state with animation"""
        self.set_state("processing")
        self.pulse_phase = 0.0
        GLib.timeout_add(50, self.animate_processing)
        self.show_all()

    def hide_overlay(self):
        """Hide the overlay"""
        self.state = "idle"
        self.hide()


class VoiceToTextDaemon:
    """Main daemon coordinating recording, processing, and UI"""

    def __init__(self):
        self.overlay = CircularOverlay()
        self.recording = False
        self.record_process = None
        self.current_recording_file = None
        self.pressed_keys = set()
        self.level_thread = None
        self.stop_monitoring = False

    def _check_combo(self):
        """Check if any recording combo is pressed"""
        for combo in RECORD_COMBOS:
            if combo <= self.pressed_keys:
                return True
        return False

    def start_recording(self):
        """Start audio recording"""
        if self.recording:
            return

        self.recording = True
        self.stop_monitoring = False
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.current_recording_file = RECORDING_DIR / f"{timestamp}.wav"

        print(f"Recording: {self.current_recording_file}", file=sys.stderr)

        # Show overlay
        self.overlay.show_recording()

        # Start recording
        self.record_process = subprocess.Popen(
            ['pw-record', '--rate', '16000', '--channels', '1',
             str(self.current_recording_file)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        # Start level monitoring
        self.level_thread = threading.Thread(target=self._monitor_audio_level, daemon=True)
        self.level_thread.start()

    def _monitor_audio_level(self):
        """Monitor audio level by reading the recording file"""
        time.sleep(0.15)
        last_size = 0

        while self.recording and not self.stop_monitoring:
            try:
                if self.current_recording_file and self.current_recording_file.exists():
                    current_size = self.current_recording_file.stat().st_size

                    if current_size > last_size + 500:
                        with open(self.current_recording_file, 'rb') as f:
                            skip_to = max(44, current_size - 1600)
                            f.seek(skip_to)
                            chunk = f.read()

                            if len(chunk) >= 2:
                                try:
                                    samples = struct.unpack(f'<{len(chunk)//2}h', chunk[:len(chunk)//2*2])
                                    if samples:
                                        rms = (sum(s*s for s in samples) / len(samples)) ** 0.5
                                        level = min(1.0, rms / 6000.0)
                                        is_speech = level > 0.1
                                        GLib.idle_add(self.overlay.update_level, level, is_speech)
                                except struct.error:
                                    pass
                        last_size = current_size
                    else:
                        GLib.idle_add(self.overlay.update_level, 0.02, False)

            except Exception as e:
                print(f"Level error: {e}", file=sys.stderr)

            time.sleep(0.04)

    def stop_recording(self):
        """Stop recording and process audio"""
        if not self.recording:
            return

        print("Processing...", file=sys.stderr)
        self.recording = False
        self.stop_monitoring = True

        if self.record_process:
            try:
                self.record_process.send_signal(signal.SIGINT)
                self.record_process.wait(timeout=2)
            except:
                self.record_process.kill()
            self.record_process = None

        self.overlay.show_processing()

        recording_file = self.current_recording_file
        self.current_recording_file = None

        thread = threading.Thread(
            target=self._process_recording,
            args=(recording_file,),
            daemon=True
        )
        thread.start()

    def _process_recording(self, recording_file):
        """Process recording with whisper"""
        try:
            time.sleep(0.3)

            if not recording_file or not recording_file.exists():
                self._notify("Recording file not found")
                GLib.idle_add(self.overlay.hide_overlay)
                return

            file_size = recording_file.stat().st_size
            if file_size < 10000:
                self._notify("Recording too short")
                GLib.idle_add(self.overlay.hide_overlay)
                recording_file.unlink(missing_ok=True)
                return

            result = subprocess.run(
                [WHISPER_BIN, '-m', WHISPER_MODEL, '-f', str(recording_file),
                 '-nt', '-np'],
                capture_output=True, text=True, timeout=60
            )

            lines = result.stdout.strip().split('\n')
            transcript_lines = []
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                if any(x in line.lower() for x in ['whisper', 'error:', 'warning',
                        'deprecated', 'please use', 'github.com', 'model_load']):
                    continue
                transcript_lines.append(line)

            transcript = ' '.join(transcript_lines).strip()
            transcript = ' '.join(transcript.split())

            if not transcript or '[BLANK_AUDIO]' in transcript:
                self._notify("No speech detected")
            else:
                subprocess.run(['xclip', '-selection', 'clipboard'],
                             input=transcript.encode(), check=True)
                subprocess.run(['xclip', '-selection', 'primary'],
                             input=transcript.encode(), check=True)

                transcript_file = TRANSCRIPT_DIR / f"{recording_file.stem}_transcript.txt"
                transcript_file.write_text(transcript)

                display_text = transcript[:60] + "..." if len(transcript) > 60 else transcript
                self._notify(f"Copied: {display_text}")
                print(f"Transcript: {transcript}", file=sys.stderr)

        except subprocess.TimeoutExpired:
            self._notify("Processing timed out")
        except Exception as e:
            self._notify(f"Error: {str(e)[:40]}")
            print(f"Error: {e}", file=sys.stderr)
        finally:
            GLib.idle_add(self.overlay.hide_overlay)

    def _notify(self, message):
        """Send desktop notification"""
        try:
            subprocess.run(['notify-send', '-t', '3000', 'Voice to Text', message],
                         check=False, capture_output=True)
        except:
            pass
        print(f"Notify: {message}", file=sys.stderr)

    def on_key_press(self, key):
        """Handle key press"""
        self.pressed_keys.add(key)
        if self._check_combo() and not self.recording:
            GLib.idle_add(self.start_recording)

    def on_key_release(self, key):
        """Handle key release"""
        self.pressed_keys.discard(key)
        if self.recording:
            if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r,
                      keyboard.Key.alt_l, keyboard.Key.alt_r,
                      keyboard.Key.space):
                GLib.idle_add(self.stop_recording)

    def run(self):
        """Start the daemon"""
        listener = keyboard.Listener(
            on_press=self.on_key_press,
            on_release=self.on_key_release
        )
        listener.start()
        print("Voice-to-Text running. Hold Ctrl+Alt+Space to record.", file=sys.stderr)

        try:
            Gtk.main()
        except KeyboardInterrupt:
            pass
        finally:
            listener.stop()
            if self.recording:
                self.stop_recording()
            print("Stopped", file=sys.stderr)


def main():
    if not Path(WHISPER_BIN).exists():
        print(f"ERROR: Whisper not found: {WHISPER_BIN}", file=sys.stderr)
        sys.exit(1)

    if not Path(WHISPER_MODEL).exists():
        print(f"ERROR: Model not found: {WHISPER_MODEL}", file=sys.stderr)
        sys.exit(1)

    import fcntl
    lock_file = Path("/tmp/voice-to-text-daemon.lock")
    lock_fd = open(lock_file, 'w')
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except IOError:
        print("Already running. Kill first: pkill -f voice-to-text-daemon", file=sys.stderr)
        sys.exit(1)

    lock_fd.write(str(os.getpid()))
    lock_fd.flush()

    def signal_handler(sig, frame):
        Gtk.main_quit()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    daemon = VoiceToTextDaemon()
    daemon.run()


if __name__ == "__main__":
    main()
