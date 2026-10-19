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

Holding a direction moves the pointer continuously, starting slowly and accelerating the longer it is held. Diagonals are supported. Pressing a new direction resets the speed.

The mouse is exposed as its own USB HID interface, since some hosts (e.g. macOS) ignore pointer reports that share an interface with a gamepad.
