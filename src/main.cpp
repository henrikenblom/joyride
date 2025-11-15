#include <Arduino.h>
#include "HID-Project.h"

uint8_t JOY_DOWN = 0x01;

volatile uint8_t currentInput = 0;
volatile uint8_t lastInput = 0;

void sendKeystrokes() {
    if (lastInput & JOY_DOWN) {
        BootKeyboard.add(KEY_DOWN);
    } else {
        BootKeyboard.remove(KEY_DOWN);
    }
    if (lastInput & 0x02) {
        // TODO: handle bit 1
    }
    if (lastInput & 0x04) {
        // TODO: handle bit 2
    }
    if (lastInput & 0x08) {
        BootKeyboard.add(KEY_0);
    } else {
        BootKeyboard.remove(KEY_0);
    }
    if (lastInput & 0x10) {
        // TODO: handle bit 4
    }
    if (lastInput & 0x20) {
        // TODO: handle bit 5
    }
    if (lastInput & 0x40) {
        // TODO: handle bit 6
    }
    if (lastInput & 0x80) {
        // TODO: handle bit 7
    }
    BootKeyboard.send();
}

void readPins() {
    uint8_t value = 0;
    for (int pin = PIN_PA00; pin <= PIN_PA07; ++pin) {
        if (digitalRead(pin) == LOW) {
            value |= 1 << (pin - PIN_PA00);
        }
    }
    currentInput = value;
    if (currentInput != lastInput) {
        lastInput = currentInput;
        sendKeystrokes();
    }
}

void setup() {
    BootKeyboard.begin();
    BootKeyboard.releaseAll();
    for (int pin = PIN_PA00; pin <= PIN_PA07; ++pin) {
        pinMode(pin, INPUT_PULLUP);
    }
}

void loop() {

}
