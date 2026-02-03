#!/usr/bin/env python3
"""Test keyboard detection - run this in your terminal"""
from pynput import keyboard
import time

print("Testing keyboard detection...")
print("Press Ctrl+Alt+Space (hold all three keys)")
print("You have 10 seconds. Press Ctrl+C to exit early.\n")

pressed = set()
detected = False

def on_press(key):
    global detected
    pressed.add(key)

    # Show what's pressed
    key_names = []
    for k in pressed:
        try:
            key_names.append(k.char if hasattr(k, 'char') and k.char else str(k))
        except:
            key_names.append(str(k))

    print(f"Pressed: {key_names}")

    # Check for our combo
    if (keyboard.Key.ctrl_l in pressed or keyboard.Key.ctrl_r in pressed):
        if (keyboard.Key.alt_l in pressed or keyboard.Key.alt_r in pressed):
            if keyboard.Key.space in pressed:
                print("\n*** COMBO DETECTED! Ctrl+Alt+Space works! ***\n")
                detected = True

def on_release(key):
    pressed.discard(key)

try:
    with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
        start = time.time()
        while time.time() - start < 10:
            time.sleep(0.1)
            if detected:
                break

    if detected:
        print("SUCCESS: Keyboard detection works!")
    else:
        print("No combo detected in 10 seconds.")

except KeyboardInterrupt:
    print("\nExited.")
