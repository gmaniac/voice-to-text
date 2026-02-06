#!/usr/bin/env python3
"""
Voice-to-Text Daemon with Hold-to-Record
- Hold Ctrl+Alt+Space (Linux/Windows) or Cmd+Alt+Space (macOS) to record
- Circular overlay with radial audio visualization
- Processes audio with whisper.cpp on release
- Cross-platform: Linux, macOS, and Windows
"""

import subprocess
import threading
import time
import os
import signal
import sys
import struct
import math
import platform
from pathlib import Path
from datetime import datetime

# Detect platform
IS_MACOS = platform.system() == "Darwin"
IS_LINUX = platform.system() == "Linux"
IS_WINDOWS = platform.system() == "Windows"

# Platform-specific imports
if IS_LINUX:
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GLib
elif IS_MACOS:
    # macOS uses AppKit for overlay
    try:
        from AppKit import (NSWindow, NSView, NSColor, NSBezierPath,
                           NSApplication, NSFloatingWindowLevel,
                           NSBorderlessWindowMask, NSBackingStoreBuffered,
                           NSScreen, NSTimer, NSRunLoop, NSDefaultRunLoopMode,
                           NSFont, NSFontAttributeName, NSForegroundColorAttributeName,
                           NSMutableDictionary, NSString, NSMakeRect, NSMakePoint)
        from PyObjCTools import AppHelper
        import objc
        APPKIT_AVAILABLE = True
    except ImportError:
        APPKIT_AVAILABLE = False
        print("AppKit not available - overlay disabled on macOS", file=sys.stderr)
elif IS_WINDOWS:
    # Windows uses tkinter for overlay (comes with Python)
    import tkinter as tk
    try:
        import sounddevice as sd
        import numpy as np
        SOUNDDEVICE_AVAILABLE = True
    except ImportError:
        SOUNDDEVICE_AVAILABLE = False
        print("sounddevice not available - using PowerShell fallback", file=sys.stderr)

# Try to import pynput
PYNPUT_AVAILABLE = False
keyboard = None
try:
    from pynput import keyboard
    PYNPUT_AVAILABLE = True
except ImportError as e:
    print(f"pynput not available: {e}", file=sys.stderr)
    sys.exit(1)

# Paths - updated by install.sh
WHISPER_BIN = "INSTALL_DIR/whisper.cpp/build/bin/whisper-cli"
WHISPER_MODEL = "INSTALL_DIR/whisper.cpp/models/ggml-base.en.bin"
RECORDING_DIR = Path("INSTALL_DIR/recordings")
TRANSCRIPT_DIR = Path("INSTALL_DIR/transcripts")

# Ensure directories exist
RECORDING_DIR.mkdir(parents=True, exist_ok=True)
TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

# Key combinations for recording
if IS_MACOS:
    # Cmd+Alt+Space on macOS
    RECORD_COMBOS = [
        {keyboard.Key.cmd, keyboard.Key.alt_l, keyboard.Key.space},
        {keyboard.Key.cmd, keyboard.Key.alt_r, keyboard.Key.space},
        {keyboard.Key.cmd_r, keyboard.Key.alt_l, keyboard.Key.space},
        {keyboard.Key.cmd_r, keyboard.Key.alt_r, keyboard.Key.space},
    ]
    MODIFIER_KEYS = (keyboard.Key.cmd, keyboard.Key.cmd_r,
                     keyboard.Key.alt_l, keyboard.Key.alt_r,
                     keyboard.Key.space)
else:
    # Ctrl+Alt+Space on Linux and Windows
    RECORD_COMBOS = [
        {keyboard.Key.ctrl_l, keyboard.Key.alt_l, keyboard.Key.space},
        {keyboard.Key.ctrl_r, keyboard.Key.alt_l, keyboard.Key.space},
        {keyboard.Key.ctrl_l, keyboard.Key.alt_r, keyboard.Key.space},
        {keyboard.Key.ctrl_r, keyboard.Key.alt_r, keyboard.Key.space},
    ]
    MODIFIER_KEYS = (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r,
                     keyboard.Key.alt_l, keyboard.Key.alt_r,
                     keyboard.Key.space)


# =============================================================================
# Platform-specific utilities
# =============================================================================

def record_audio(output_path):
    """Start audio recording, returns process handle or recording thread"""
    if IS_MACOS:
        # Use sox on macOS (installed via Homebrew)
        return subprocess.Popen(
            ['sox', '-d', '-r', '16000', '-c', '1', '-b', '16', str(output_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    elif IS_WINDOWS:
        # Use sounddevice on Windows if available, else PowerShell fallback
        if SOUNDDEVICE_AVAILABLE:
            return WindowsRecorder(output_path)
        else:
            # PowerShell fallback using ffmpeg (if installed)
            return subprocess.Popen(
                ['ffmpeg', '-f', 'dshow', '-i', 'audio=Microphone',
                 '-ar', '16000', '-ac', '1', str(output_path), '-y'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
    else:
        # Use pw-record on Linux
        return subprocess.Popen(
            ['pw-record', '--rate', '16000', '--channels', '1', str(output_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )


class WindowsRecorder:
    """Recording class for Windows using sounddevice"""

    def __init__(self, output_path):
        self.output_path = output_path
        self.recording = True
        self.frames = []
        self.sample_rate = 16000
        self.thread = threading.Thread(target=self._record, daemon=True)
        self.thread.start()

    def _record(self):
        """Record audio in a separate thread"""
        import wave

        def callback(indata, frames, time_info, status):
            if self.recording:
                self.frames.append(indata.copy())

        with sd.InputStream(samplerate=self.sample_rate, channels=1,
                           dtype='int16', callback=callback):
            while self.recording:
                time.sleep(0.1)

        # Write to WAV file
        if self.frames:
            with wave.open(str(self.output_path), 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)  # 16-bit
                wf.setframerate(self.sample_rate)
                wf.writeframes(np.concatenate(self.frames).tobytes())

    def send_signal(self, sig):
        """Stop recording (mimics subprocess interface)"""
        self.recording = False

    def wait(self, timeout=None):
        """Wait for recording to finish"""
        self.thread.join(timeout=timeout)

    def kill(self):
        """Force stop"""
        self.recording = False


def copy_to_clipboard(text):
    """Copy text to system clipboard"""
    if IS_MACOS:
        subprocess.run(['pbcopy'], input=text.encode(), check=True)
    elif IS_WINDOWS:
        # Use clip.exe on Windows
        subprocess.run(['clip'], input=text.encode('utf-16-le'), check=True,
                      creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        subprocess.run(['xclip', '-selection', 'clipboard'],
                      input=text.encode(), check=True)
        subprocess.run(['xclip', '-selection', 'primary'],
                      input=text.encode(), check=True)


def send_notification(title, message):
    """Send system notification"""
    try:
        if IS_MACOS:
            # Use osascript for macOS notifications
            script = f'display notification "{message}" with title "{title}"'
            subprocess.run(['osascript', '-e', script], check=False, capture_output=True)
        elif IS_WINDOWS:
            # Use PowerShell toast notification on Windows
            ps_script = f'''
            [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
            $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
            $textNodes = $template.GetElementsByTagName("text")
            $textNodes.Item(0).AppendChild($template.CreateTextNode("{title}")) | Out-Null
            $textNodes.Item(1).AppendChild($template.CreateTextNode("{message}")) | Out-Null
            $toast = [Windows.UI.Notifications.ToastNotification]::new($template)
            [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("Voice-to-Text").Show($toast)
            '''
            subprocess.run(['powershell', '-Command', ps_script],
                          check=False, capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0)
        else:
            subprocess.run(['notify-send', '-t', '3000', title, message],
                          check=False, capture_output=True)
    except:
        pass
    print(f"Notify: {message}", file=sys.stderr)


def get_focused_window_geometry():
    """Get geometry of focused window, returns (x, y, width, height) or None"""
    if IS_MACOS:
        # macOS - just use screen center for now
        return None
    elif IS_WINDOWS:
        # Windows - use ctypes to get foreground window geometry
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if hwnd:
                rect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                return (rect.left, rect.top,
                       rect.right - rect.left, rect.bottom - rect.top)
        except:
            pass
        return None
    else:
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
                    return (geom['X'], geom['Y'], geom['WIDTH'], geom['HEIGHT'])
        except:
            pass
    return None


# =============================================================================
# Linux GTK Overlay
# =============================================================================

if IS_LINUX:
    class CircularOverlay(Gtk.Window):
        """Circular overlay with microphone icon and radial audio visualization"""

        def __init__(self):
            super().__init__(type=Gtk.WindowType.POPUP)

            self.size = 140

            self.set_decorated(False)
            self.set_keep_above(True)
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_accept_focus(False)
            self.set_can_focus(False)
            self.set_resizable(False)

            screen = self.get_screen()
            visual = screen.get_rgba_visual()
            if visual:
                self.set_visual(visual)
            self.set_app_paintable(True)

            self.set_size_request(self.size, self.size)

            self.drawing_area = Gtk.DrawingArea()
            self.drawing_area.set_size_request(self.size, self.size)
            self.drawing_area.connect('draw', self.on_draw)
            self.add(self.drawing_area)

            self.audio_level = 0.0
            self.level_history = [0.0] * 32
            self.is_speech = False
            self.state = "idle"
            self.pulse_phase = 0.0

            self.connect('draw', self.on_draw_window)

        def on_draw_window(self, widget, cr):
            cr.set_source_rgba(0, 0, 0, 0)
            cr.set_operator(0)
            cr.paint()
            cr.set_operator(1)
            return False

        def on_draw(self, widget, cr):
            width = widget.get_allocated_width()
            height = widget.get_allocated_height()
            cx, cy = width / 2, height / 2

            outer_radius = min(width, height) / 2 - 5
            inner_radius = outer_radius - 20
            mic_radius = inner_radius - 8

            cr.set_source_rgba(0.08, 0.08, 0.08, 0.95)
            cr.arc(cx, cy, outer_radius, 0, 2 * math.pi)
            cr.fill()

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

            if self.state == "recording":
                num_bars = 32
                for i, level in enumerate(self.level_history):
                    angle = (i / num_bars) * 2 * math.pi - math.pi / 2
                    bar_height = 4 + level * 18

                    if level > 0.1:
                        alpha = 0.5 + level * 0.5
                        cr.set_source_rgba(1, 1, 1, alpha)
                    else:
                        cr.set_source_rgba(0.5, 0.5, 0.5, 0.4)

                    start_r = inner_radius + 5
                    end_r = start_r + bar_height

                    x1 = cx + start_r * math.cos(angle)
                    y1 = cy + start_r * math.sin(angle)
                    x2 = cx + end_r * math.cos(angle)
                    y2 = cy + end_r * math.sin(angle)

                    cr.set_line_width(3)
                    cr.set_line_cap(1)
                    cr.move_to(x1, y1)
                    cr.line_to(x2, y2)
                    cr.stroke()

            elif self.state == "processing":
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

            self._draw_microphone(cr, cx, cy, mic_radius * 0.5)
            return True

        def _draw_microphone(self, cr, cx, cy, scale):
            mic_width = scale * 0.6
            mic_height = scale * 1.0
            mic_top = cy - mic_height * 0.6

            cr.set_source_rgba(1, 1, 1, 0.95)

            cr.arc(cx, mic_top + mic_width/2, mic_width/2, math.pi, 0)
            cr.line_to(cx + mic_width/2, mic_top + mic_height - mic_width/2)
            cr.arc(cx, mic_top + mic_height - mic_width/2, mic_width/2, 0, math.pi)
            cr.close_path()
            cr.fill()

            stand_top = mic_top + mic_height + 3
            stand_radius = mic_width * 0.8
            cr.set_line_width(3)
            cr.arc(cx, mic_top + mic_height * 0.7, stand_radius, 0.2 * math.pi, 0.8 * math.pi)
            cr.stroke()

            stem_top = stand_top + stand_radius * 0.5
            stem_bottom = stem_top + scale * 0.3
            cr.set_line_width(3)
            cr.move_to(cx, stem_top)
            cr.line_to(cx, stem_bottom)
            cr.stroke()

            base_width = scale * 0.5
            cr.move_to(cx - base_width/2, stem_bottom)
            cr.line_to(cx + base_width/2, stem_bottom)
            cr.stroke()

        def update_level(self, level, is_speech):
            self.audio_level = level
            self.is_speech = is_speech
            self.level_history.pop(0)
            self.level_history.append(level)
            self.drawing_area.queue_draw()

        def set_state(self, state):
            self.state = state
            self.drawing_area.queue_draw()

        def animate_processing(self):
            if self.state == "processing":
                self.pulse_phase += 0.15
                self.drawing_area.queue_draw()
                return True
            return False

        def position_at_focused_window(self):
            geom = get_focused_window_geometry()
            if geom:
                x, y, w, h = geom
                self.move(x + (w - self.size) // 2, y + h - self.size - 40)
            else:
                screen = Gdk.Screen.get_default()
                self.move((screen.get_width() - self.size) // 2,
                         screen.get_height() - self.size - 50)

        def show_recording(self):
            self.set_state("recording")
            self.level_history = [0.0] * 32
            self.position_at_focused_window()
            self.show_all()
            self.present()

        def show_processing(self):
            self.set_state("processing")
            self.pulse_phase = 0.0
            GLib.timeout_add(50, self.animate_processing)
            self.show_all()

        def hide_overlay(self):
            self.state = "idle"
            self.hide()


# =============================================================================
# macOS Overlay (simplified - uses terminal notification approach)
# =============================================================================

if IS_MACOS:
    class MacOSOverlay:
        """Simplified overlay for macOS using a floating window"""

        def __init__(self):
            self.state = "idle"
            self.level_history = [0.0] * 32
            self.audio_level = 0.0
            self.window = None
            self.timer = None

            if APPKIT_AVAILABLE:
                self._setup_window()

        def _setup_window(self):
            """Setup the floating overlay window"""
            # Create a simple floating window
            self.size = 140
            screen = NSScreen.mainScreen()
            screen_frame = screen.frame()

            # Position at bottom center
            x = (screen_frame.size.width - self.size) / 2
            y = 100  # From bottom

            rect = NSMakeRect(x, y, self.size, self.size)

            self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                rect,
                NSBorderlessWindowMask,
                NSBackingStoreBuffered,
                False
            )
            self.window.setLevel_(NSFloatingWindowLevel)
            self.window.setOpaque_(False)
            self.window.setBackgroundColor_(NSColor.clearColor())
            self.window.setIgnoresMouseEvents_(True)

            # Create custom view for drawing
            self.view = OverlayView.alloc().initWithFrame_(NSMakeRect(0, 0, self.size, self.size))
            self.view.overlay = self
            self.window.setContentView_(self.view)

        def update_level(self, level, is_speech):
            self.audio_level = level
            self.level_history.pop(0)
            self.level_history.append(level)
            if APPKIT_AVAILABLE and self.view:
                self.view.setNeedsDisplay_(True)

        def set_state(self, state):
            self.state = state
            if APPKIT_AVAILABLE and self.view:
                self.view.setNeedsDisplay_(True)

        def show_recording(self):
            self.set_state("recording")
            self.level_history = [0.0] * 32
            if APPKIT_AVAILABLE and self.window:
                self.window.orderFront_(None)
            else:
                # Fallback: just print to console
                print("🎤 Recording...", file=sys.stderr)

        def show_processing(self):
            self.set_state("processing")
            if APPKIT_AVAILABLE and self.window:
                self.window.orderFront_(None)
            else:
                print("⏳ Processing...", file=sys.stderr)

        def hide_overlay(self):
            self.state = "idle"
            if APPKIT_AVAILABLE and self.window:
                self.window.orderOut_(None)

    if APPKIT_AVAILABLE:
        class OverlayView(NSView):
            """Custom NSView for drawing the circular overlay"""

            overlay = None

            def drawRect_(self, rect):
                if not self.overlay:
                    return

                # Clear background
                NSColor.clearColor().set()
                NSBezierPath.fillRect_(rect)

                cx = rect.size.width / 2
                cy = rect.size.height / 2
                outer_radius = min(rect.size.width, rect.size.height) / 2 - 5
                inner_radius = outer_radius - 20

                # Draw dark circle background
                NSColor.colorWithCalibratedRed_green_blue_alpha_(0.08, 0.08, 0.08, 0.95).set()
                path = NSBezierPath.bezierPathWithOvalInRect_(
                    NSMakeRect(cx - outer_radius, cy - outer_radius,
                              outer_radius * 2, outer_radius * 2)
                )
                path.fill()

                # Draw microphone icon (simplified)
                NSColor.whiteColor().set()
                mic_width = 15
                mic_height = 25
                mic_rect = NSMakeRect(cx - mic_width/2, cy - mic_height/2 + 5,
                                     mic_width, mic_height)
                mic_path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    mic_rect, mic_width/2, mic_width/2
                )
                mic_path.fill()

                # Draw stand
                stand_path = NSBezierPath.bezierPath()
                stand_path.setLineWidth_(2)
                stand_path.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_(
                    NSMakePoint(cx, cy - 5), 12, 200, 340
                )
                stand_path.stroke()

                # Draw audio level bars if recording
                if self.overlay.state == "recording":
                    num_bars = 32
                    for i, level in enumerate(self.overlay.level_history):
                        angle = (i / num_bars) * 2 * math.pi - math.pi / 2
                        bar_height = 4 + level * 18

                        if level > 0.1:
                            NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.5 + level * 0.5).set()
                        else:
                            NSColor.colorWithCalibratedWhite_alpha_(0.5, 0.4).set()

                        start_r = inner_radius + 5
                        end_r = start_r + bar_height

                        x1 = cx + start_r * math.cos(angle)
                        y1 = cy + start_r * math.sin(angle)
                        x2 = cx + end_r * math.cos(angle)
                        y2 = cy + end_r * math.sin(angle)

                        bar_path = NSBezierPath.bezierPath()
                        bar_path.setLineWidth_(3)
                        bar_path.setLineCapStyle_(1)  # Round
                        bar_path.moveToPoint_(NSMakePoint(x1, y1))
                        bar_path.lineToPoint_(NSMakePoint(x2, y2))
                        bar_path.stroke()


# =============================================================================
# Windows Overlay (using tkinter)
# =============================================================================

if IS_WINDOWS:
    class WindowsOverlay:
        """Circular overlay for Windows using tkinter"""

        def __init__(self):
            self.state = "idle"
            self.level_history = [0.0] * 32
            self.audio_level = 0.0
            self.size = 140
            self.root = None
            self.canvas = None
            self.pulse_phase = 0.0
            self._setup_window()

        def _setup_window(self):
            """Setup the floating overlay window"""
            self.root = tk.Tk()
            self.root.withdraw()  # Hide initially

            # Remove window decorations and make it topmost
            self.root.overrideredirect(True)
            self.root.attributes('-topmost', True)
            self.root.attributes('-alpha', 0.95)

            # Make window click-through (Windows-specific)
            try:
                self.root.attributes('-transparentcolor', 'black')
            except:
                pass

            # Create canvas for drawing
            self.canvas = tk.Canvas(
                self.root, width=self.size, height=self.size,
                bg='black', highlightthickness=0
            )
            self.canvas.pack()

            # Position at bottom center of screen
            screen_width = self.root.winfo_screenwidth()
            screen_height = self.root.winfo_screenheight()
            x = (screen_width - self.size) // 2
            y = screen_height - self.size - 100
            self.root.geometry(f"{self.size}x{self.size}+{x}+{y}")

        def _draw(self):
            """Draw the overlay"""
            if not self.canvas:
                return

            self.canvas.delete("all")
            cx, cy = self.size / 2, self.size / 2
            outer_radius = self.size / 2 - 5
            inner_radius = outer_radius - 20

            # Dark circle background
            self.canvas.create_oval(
                cx - outer_radius, cy - outer_radius,
                cx + outer_radius, cy + outer_radius,
                fill='#141414', outline=''
            )

            # Draw guide dots
            dot_radius = inner_radius + 2
            for i in range(48):
                angle = (i / 48) * 2 * math.pi - math.pi / 2
                dot_x = cx + dot_radius * math.cos(angle)
                dot_y = cy + dot_radius * math.sin(angle)
                self.canvas.create_oval(
                    dot_x - 1.2, dot_y - 1.2, dot_x + 1.2, dot_y + 1.2,
                    fill='#666666', outline=''
                )

            # Draw audio level bars if recording
            if self.state == "recording":
                for i, level in enumerate(self.level_history):
                    angle = (i / 32) * 2 * math.pi - math.pi / 2
                    bar_height = 4 + level * 18

                    if level > 0.1:
                        alpha = int(128 + level * 127)
                        color = f'#{alpha:02x}{alpha:02x}{alpha:02x}'
                    else:
                        color = '#666666'

                    start_r = inner_radius + 5
                    end_r = start_r + bar_height

                    x1 = cx + start_r * math.cos(angle)
                    y1 = cy + start_r * math.sin(angle)
                    x2 = cx + end_r * math.cos(angle)
                    y2 = cy + end_r * math.sin(angle)

                    self.canvas.create_line(x1, y1, x2, y2, fill=color, width=3)

            elif self.state == "processing":
                # Processing spinner
                for i in range(8):
                    angle = self.pulse_phase + (i / 8) * 2 * math.pi
                    alpha = int(50 + 150 * ((8 - i) / 8))
                    color = f'#6699{alpha:02x}'

                    arc_start = angle - 0.15
                    arc_end = angle + 0.15
                    x1 = cx + (inner_radius + 10) * math.cos(arc_start)
                    y1 = cy + (inner_radius + 10) * math.sin(arc_start)
                    x2 = cx + (inner_radius + 10) * math.cos(arc_end)
                    y2 = cy + (inner_radius + 10) * math.sin(arc_end)
                    self.canvas.create_line(x1, y1, x2, y2, fill=color, width=4)

            # Draw microphone icon
            mic_width = 18
            mic_height = 30
            mic_top = cy - mic_height * 0.5

            # Microphone body (rounded rectangle via oval)
            self.canvas.create_oval(
                cx - mic_width/2, mic_top,
                cx + mic_width/2, mic_top + mic_height,
                fill='white', outline=''
            )

            # Microphone stand (arc)
            self.canvas.create_arc(
                cx - 15, cy - 10, cx + 15, cy + 20,
                start=200, extent=140, style='arc',
                outline='white', width=3
            )

            # Stand stem
            self.canvas.create_line(cx, cy + 15, cx, cy + 25, fill='white', width=3)

            # Stand base
            self.canvas.create_line(cx - 10, cy + 25, cx + 10, cy + 25, fill='white', width=3)

        def update_level(self, level, is_speech):
            self.audio_level = level
            self.level_history.pop(0)
            self.level_history.append(level)
            if self.root:
                self.root.after(0, self._draw)

        def set_state(self, state):
            self.state = state
            if self.root:
                self.root.after(0, self._draw)

        def _animate_processing(self):
            if self.state == "processing":
                self.pulse_phase += 0.15
                self._draw()
                self.root.after(50, self._animate_processing)

        def show_recording(self):
            self.set_state("recording")
            self.level_history = [0.0] * 32
            if self.root:
                # Position at focused window
                geom = get_focused_window_geometry()
                if geom:
                    x, y, w, h = geom
                    self.root.geometry(f"{self.size}x{self.size}+{x + (w - self.size) // 2}+{y + h - self.size - 40}")
                self.root.deiconify()
                self.root.lift()

        def show_processing(self):
            self.set_state("processing")
            self.pulse_phase = 0.0
            if self.root:
                self.root.after(50, self._animate_processing)

        def hide_overlay(self):
            self.state = "idle"
            if self.root:
                self.root.withdraw()

        def mainloop(self):
            """Run tkinter mainloop"""
            if self.root:
                self.root.mainloop()

        def quit(self):
            """Quit tkinter"""
            if self.root:
                self.root.quit()


# =============================================================================
# Main Daemon Class
# =============================================================================

class VoiceToTextDaemon:
    """Main daemon coordinating recording, processing, and UI"""

    def __init__(self):
        if IS_LINUX:
            self.overlay = CircularOverlay()
        elif IS_MACOS:
            self.overlay = MacOSOverlay()
        elif IS_WINDOWS:
            self.overlay = WindowsOverlay()
        else:
            self.overlay = None

        self.recording = False
        self.record_process = None
        self.current_recording_file = None
        self.pressed_keys = set()
        self.level_thread = None
        self.stop_monitoring = False

    def _check_combo(self):
        for combo in RECORD_COMBOS:
            if combo <= self.pressed_keys:
                return True
        return False

    def start_recording(self):
        if self.recording:
            return

        self.recording = True
        self.stop_monitoring = False
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.current_recording_file = RECORDING_DIR / f"{timestamp}.wav"

        print(f"Recording: {self.current_recording_file}", file=sys.stderr)

        if self.overlay:
            if IS_LINUX:
                self.overlay.show_recording()
            else:
                self.overlay.show_recording()

        self.record_process = record_audio(self.current_recording_file)

        self.level_thread = threading.Thread(target=self._monitor_audio_level, daemon=True)
        self.level_thread.start()

    def _monitor_audio_level(self):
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

                                        if IS_LINUX:
                                            from gi.repository import GLib
                                            GLib.idle_add(self.overlay.update_level, level, is_speech)
                                        elif self.overlay:
                                            self.overlay.update_level(level, is_speech)
                                except struct.error:
                                    pass
                        last_size = current_size
                    else:
                        if IS_LINUX:
                            from gi.repository import GLib
                            GLib.idle_add(self.overlay.update_level, 0.02, False)
                        elif self.overlay:
                            self.overlay.update_level(0.02, False)

            except Exception as e:
                print(f"Level error: {e}", file=sys.stderr)

            time.sleep(0.04)

    def stop_recording(self):
        if not self.recording:
            return

        print("Processing...", file=sys.stderr)
        self.recording = False
        self.stop_monitoring = True

        if self.record_process:
            try:
                if IS_WINDOWS:
                    # Windows doesn't have SIGINT, use terminate
                    self.record_process.send_signal(signal.SIGTERM) if hasattr(self.record_process, 'send_signal') else None
                else:
                    self.record_process.send_signal(signal.SIGINT)
                self.record_process.wait(timeout=2)
            except:
                if hasattr(self.record_process, 'kill'):
                    self.record_process.kill()
            self.record_process = None

        if self.overlay:
            if IS_LINUX:
                self.overlay.show_processing()
            else:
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
        try:
            time.sleep(0.3)

            if not recording_file or not recording_file.exists():
                send_notification("Voice to Text", "Recording file not found")
                self._hide_overlay()
                return

            file_size = recording_file.stat().st_size
            if file_size < 10000:
                send_notification("Voice to Text", "Recording too short")
                self._hide_overlay()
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
                send_notification("Voice to Text", "No speech detected")
            else:
                copy_to_clipboard(transcript)

                transcript_file = TRANSCRIPT_DIR / f"{recording_file.stem}_transcript.txt"
                transcript_file.write_text(transcript)

                display_text = transcript[:60] + "..." if len(transcript) > 60 else transcript
                send_notification("Voice to Text", f"Copied: {display_text}")
                print(f"Transcript: {transcript}", file=sys.stderr)

        except subprocess.TimeoutExpired:
            send_notification("Voice to Text", "Processing timed out")
        except Exception as e:
            send_notification("Voice to Text", f"Error: {str(e)[:40]}")
            print(f"Error: {e}", file=sys.stderr)
        finally:
            self._hide_overlay()

    def _hide_overlay(self):
        if self.overlay:
            if IS_LINUX:
                from gi.repository import GLib
                GLib.idle_add(self.overlay.hide_overlay)
            else:
                self.overlay.hide_overlay()

    def on_key_press(self, key):
        self.pressed_keys.add(key)
        if self._check_combo() and not self.recording:
            if IS_LINUX:
                from gi.repository import GLib
                GLib.idle_add(self.start_recording)
            else:
                self.start_recording()

    def on_key_release(self, key):
        self.pressed_keys.discard(key)
        if self.recording:
            if key in MODIFIER_KEYS:
                if IS_LINUX:
                    from gi.repository import GLib
                    GLib.idle_add(self.stop_recording)
                else:
                    self.stop_recording()

    def run(self):
        listener = keyboard.Listener(
            on_press=self.on_key_press,
            on_release=self.on_key_release
        )
        listener.start()

        hotkey = "Cmd+Alt+Space" if IS_MACOS else "Ctrl+Alt+Space"
        print(f"Voice-to-Text running. Hold {hotkey} to record.", file=sys.stderr)

        try:
            if IS_LINUX:
                Gtk.main()
            elif IS_MACOS and APPKIT_AVAILABLE:
                AppHelper.runConsoleEventLoop()
            elif IS_WINDOWS and self.overlay:
                # Run tkinter mainloop for Windows
                self.overlay.mainloop()
            else:
                # Fallback: simple loop
                while True:
                    time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            listener.stop()
            if self.recording:
                self.stop_recording()
            if IS_WINDOWS and self.overlay:
                self.overlay.quit()
            print("Stopped", file=sys.stderr)


def main():
    if not Path(WHISPER_BIN).exists():
        print(f"ERROR: Whisper not found: {WHISPER_BIN}", file=sys.stderr)
        sys.exit(1)

    if not Path(WHISPER_MODEL).exists():
        print(f"ERROR: Model not found: {WHISPER_MODEL}", file=sys.stderr)
        sys.exit(1)

    # Platform-specific file locking
    if IS_WINDOWS:
        import msvcrt
        lock_file = Path(os.environ.get('TEMP', 'C:\\Temp')) / "voice-to-text-daemon.lock"
        lock_fd = open(lock_file, 'w')
        try:
            msvcrt.locking(lock_fd.fileno(), msvcrt.LK_NBLCK, 1)
        except IOError:
            print("Already running. Check Task Manager for voice-to-text-daemon", file=sys.stderr)
            sys.exit(1)
    else:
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
        if IS_LINUX:
            Gtk.main_quit()
        elif IS_WINDOWS:
            pass  # Windows handles this differently
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    if not IS_WINDOWS:
        signal.signal(signal.SIGTERM, signal_handler)

    daemon = VoiceToTextDaemon()
    daemon.run()


if __name__ == "__main__":
    main()
