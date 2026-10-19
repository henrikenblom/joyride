# joyride

## Modes

Press the mode switch to cycle through the modes. The selected mode is shown on the display and persists between restarts.

| Mode     | Directions             | Fire        | Double-tap up | Double-tap down |
|----------|------------------------|-------------|---------------|-----------------|
| Keyboard | Arrow keys             | Space       | E             | Q               |
| Gamepad  | X/Y axes               | Button 1    | Button 2      | Button 3        |
| Boot KB  | Arrow keys (boot protocol) | Space   | E             | Q               |
| Mouse    | Relative pointer movement | Left click | Right click | Middle click    |

### Mouse

Holding a direction moves the pointer continuously, starting slowly and accelerating the longer it is held. Diagonals are supported, and changing or adding a direction while one is held keeps the current speed. The speed only resets once all directions have been released for longer than a short grace period (250 ms), so quick direction changes stay accelerated.

The two buttons next to the mode switch adjust the overall pointer speed (levels 1–9, default 5) while in mouse mode. The current level is shown next to the mode name and persists between restarts.

The mouse is exposed as its own USB HID interface, since some hosts (e.g. macOS) ignore pointer reports that share an interface with a gamepad.
