#!/usr/bin/env python3
"""Test overlay window - run this in your terminal"""
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk, GLib
import subprocess

class TestOverlay(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)  # Use TOPLEVEL for testing

        self.set_title("Voice to Text - Test Overlay")
        self.set_default_size(250, 80)
        self.set_decorated(True)  # Keep decorations for testing
        self.set_keep_above(True)

        # Make window semi-transparent
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.set_app_paintable(True)

        # Main container
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_start(16)
        box.set_margin_end(16)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        self.add(box)

        # Status label
        label = Gtk.Label()
        label.set_markup('<span font="14"><b>🎤 Recording Test</b></span>')
        box.pack_start(label, False, False, 0)

        # Simulated level bar
        self.level_bar = Gtk.ProgressBar()
        self.level_bar.set_fraction(0.5)
        self.level_bar.set_show_text(False)
        box.pack_start(self.level_bar, False, False, 0)

        # Info label
        info = Gtk.Label()
        info.set_markup('<span font="10">This window should appear.\nClose it to confirm overlay works.</span>')
        box.pack_start(info, False, False, 0)

        self.connect('destroy', Gtk.main_quit)
        self.connect('draw', self.on_draw)

        # Position at center-bottom of screen
        self.position_window()

        # Animate the level bar
        GLib.timeout_add(100, self.animate_level)

    def on_draw(self, widget, cr):
        # Red semi-transparent background
        cr.set_source_rgba(0.8, 0.1, 0.1, 0.9)
        cr.paint()
        return False

    def position_window(self):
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
                    x = geom['X'] + (geom['WIDTH'] - 250) // 2
                    y = geom['Y'] + geom['HEIGHT'] - 120
                    self.move(x, y)
                    print(f"Positioned at: {x}, {y}")
                    return
        except Exception as e:
            print(f"Position error: {e}")

        # Fallback
        screen = Gdk.Screen.get_default()
        self.move((screen.get_width() - 250) // 2, screen.get_height() - 150)

    def animate_level(self):
        import random
        self.level_bar.set_fraction(random.uniform(0.2, 0.8))
        return True  # Continue animation

print("Opening test overlay window...")
print("A red window should appear at the bottom of your focused window.")
print("Close it to confirm the overlay system works.\n")

window = TestOverlay()
window.show_all()
Gtk.main()
print("Overlay test complete!")
