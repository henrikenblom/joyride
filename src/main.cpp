#include <Arduino.h>
#include "HID-Project.h"
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 32
#define OLED_RESET    (-1)

Adafruit_SSD1306 display;
bool displayInitialized = false;

uint16_t JOY_DOWN = 0b0000000000000010;
uint16_t JOY_LEFT = 0b0000000000100000;
uint16_t JOY_FIRE = 0b0000000000000100;
uint16_t JOY_UP = 0b0000000010000000;
uint16_t JOY_RIGHT = 0b0000000001000000;
uint16_t SWITCH1 = 0b0000000000010000;
uint16_t SWITCH2 = 0b0000000000001000;
uint16_t SWITCH3 = 0b0000000000000001;
uint16_t JOY_SPECIAL1 = 0b0000001000000000;
uint16_t JOY_SPECIAL2 = 0b0000010000000000;

constexpr int debounceSamples = 400;
constexpr unsigned long doubleTapWindowMillis = 300;

uint16_t currentInput = 0;
uint16_t lastInput = 0;
uint16_t lastHardwareInput = 0;
uint16_t pinCounts[9] = {};

unsigned long lastUpPressTime = 0;
unsigned long lastDownPressTime = 0;
bool lastUpState = false;
bool lastDownState = false;

bool isWithinDoubleTapWindow(const unsigned long lastPressTime) {
    return millis() - lastPressTime < doubleTapWindowMillis;
}

bool isPressed(uint16_t input, uint16_t mask) {
    return input & mask;
}

bool hasOtherInputsActive(uint16_t input, uint16_t excludeMask) {
    const uint16_t otherInputs = input & ~excludeMask;
    return otherInputs != 0;
}

void handleUpDoubleTap() {
    const bool currentUpState = isPressed(currentInput, JOY_UP);

    if (currentUpState && !lastUpState) {
        if (!hasOtherInputsActive(currentInput, JOY_UP) && isWithinDoubleTapWindow(lastUpPressTime)) {
            currentInput |= JOY_SPECIAL1;
            lastUpPressTime = 0;
        } else {
            lastUpPressTime = millis();
        }
    }

    lastUpState = currentUpState;
}

void handleDownDoubleTap() {
    const bool currentDownState = isPressed(currentInput, JOY_DOWN);

    if (currentDownState && !lastDownState) {
        if (!hasOtherInputsActive(currentInput, JOY_DOWN) && isWithinDoubleTapWindow(lastDownPressTime)) {
            currentInput |= JOY_SPECIAL2;
            lastDownPressTime = 0;
        } else {
            lastDownPressTime = millis();
        }
    }

    lastDownState = currentDownState;
}

void sendKeystrokes() {
    if (lastInput & JOY_UP) {
        BootKeyboard.add(KEY_UP);
    } else {
        BootKeyboard.remove(KEY_UP);
    }
    if (lastInput & JOY_DOWN) {
        BootKeyboard.add(KEY_DOWN);
    } else {
        BootKeyboard.remove(KEY_DOWN);
    }
    if (lastInput & JOY_LEFT) {
        BootKeyboard.add(KEY_LEFT);
    } else {
        BootKeyboard.remove(KEY_LEFT);
    }
    if (lastInput & JOY_RIGHT) {
        BootKeyboard.add(KEY_RIGHT);
    } else {
        BootKeyboard.remove(KEY_RIGHT);
    }
    if (lastInput & JOY_FIRE) {
        BootKeyboard.add(KEY_SPACE);
    } else {
        BootKeyboard.remove(KEY_SPACE);
    }
    if (lastInput & JOY_SPECIAL1) {
        BootKeyboard.add(KEY_E);
    } else {
        BootKeyboard.remove(KEY_E);
    }
    if (lastInput & JOY_SPECIAL2) {
        BootKeyboard.add(KEY_Q);
    } else {
        BootKeyboard.remove(KEY_Q);
    }
    if (lastInput & SWITCH1) {
        BootKeyboard.add(KEY_1);
    } else {
        BootKeyboard.remove(KEY_1);
    }
    if (lastInput & SWITCH2) {
        BootKeyboard.add(KEY_2);
    } else {
        BootKeyboard.remove(KEY_2);
    }
    if (lastInput & SWITCH3) {
        BootKeyboard.add(KEY_3);
    } else {
        BootKeyboard.remove(KEY_3);
    }
    BootKeyboard.send();
}

uint16_t readHardwareInput() {
    memset(pinCounts, 0, sizeof(pinCounts));
    for (int sample = 0; sample < debounceSamples; ++sample) {
        for (uint8_t pin = 1; pin <= 8; pin++) {
            if (digitalRead(pin) == LOW) {
                pinCounts[pin]++;
            }
        }
        if (!(PORT->Group[PORTA].IN.reg & PORT_PA03)) {
            pinCounts[0]++;
        }
    }

    uint16_t hardwareInput = 0;
    for (uint8_t pin = 0; pin <= 8; pin++) {
        if (pinCounts[pin] > debounceSamples / 2) {
            hardwareInput |= 1 << pin;
        }
    }
    return hardwareInput;
}

void updateDisplay() {
    display.clearDisplay();
    display.setCursor(0, 0);
    display.print("Inputs: ");
    for (int i = 10; i >= 0; --i) {
        display.print(lastInput >> i & 1);
    }
    display.display();
}

void readPins() {
    const uint16_t hardwareInput = readHardwareInput();

    if (hardwareInput != lastHardwareInput) {
        currentInput = hardwareInput;

        handleUpDoubleTap();
        handleDownDoubleTap();

        lastHardwareInput = hardwareInput;
        lastInput = currentInput;
        sendKeystrokes();

        if (displayInitialized) {
            updateDisplay();
        }
    }
}

bool initializeDisplay() {
    if (!displayInitialized) {
        delay(100);
        Wire.begin();
        delay(50);
        display = Adafruit_SSD1306(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
        delay(50);
        displayInitialized = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
    }
    return displayInitialized;
}

void setup() {
    BootKeyboard.begin();
    BootKeyboard.releaseAll();
    PORT->Group[PORTA].DIRCLR.reg = PORT_PA03;
    PORT->Group[PORTA].PINCFG[3].bit.INEN = 1;
    PORT->Group[PORTA].PINCFG[3].bit.PULLEN = 1;
    PORT->Group[PORTA].OUTSET.reg = PORT_PA03;
    for (int pin = PIN_PA00; pin <= PIN_PA07; ++pin) {
        pinMode(pin, INPUT_PULLUP);
    }

    if (initializeDisplay()) {
        display.clearDisplay();
        display.setTextSize(1);
        display.setTextColor(SSD1306_WHITE);
        display.setCursor(0, 0);
        display.println("Join the joyride.");
        display.display();
    }
}

void loop() {
    readPins();
}
