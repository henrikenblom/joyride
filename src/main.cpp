#include <Arduino.h>
#include "HID-Project.h"
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 32
#define OLED_RESET    (-1) // Reset pin (not used with I2C)

Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

bool displayInitialized = false;

uint8_t JOY_DOWN = 0b00000010;
uint8_t JOY_LEFT = 0b00100000;
uint8_t JOY_FIRE = 0b00000100;
uint8_t JOY_UP = 0b10000000;
uint8_t JOY_RIGHT = 0b01000000;
uint8_t SWITCH1 = 0b00010000;
uint8_t SWITCH2 = 0b00001000;
uint8_t SWITCH3 = 0b00000001;

constexpr int debounceSamples = 1000;

volatile uint8_t currentInput = 0;
volatile uint8_t lastInput = 0;
uint16_t pinCounts[9] = {};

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

void readPins() {
    currentInput = 0;
    memset(pinCounts, 0, sizeof(pinCounts));
    for (int sample = 0; sample < debounceSamples; ++sample) {
        for (uint8_t pin = 0; pin <= 8; pin++) {
            if (digitalRead(pin) == LOW) {
                pinCounts[pin]++;
            }
        }
        if (!(PORT->Group[PORTA].IN.reg & PORT_PA03)) {
            pinCounts[0]++;
        }
        delayMicroseconds(40);
    }

    currentInput = 0;
    for (uint8_t pin = 0; pin <= 8; pin++) {
        if (pinCounts[pin] > debounceSamples / 5) {
            currentInput |= 1 << pin;
        }
    }

    if (displayInitialized) {
        display.clearDisplay();
        display.setCursor(0, 0);
        display.print("Inputs: ");
        for (int i = 7; i >= 0; --i) {
            display.print(lastInput >> i & 1);
        }
    }
    if (displayInitialized) {
        display.setCursor(0, 10);
        display.print("J: ");
        display.print((pinCounts[7] * 1000) / debounceSamples);
        display.print(" "); // JOY_UP (pin 7)
        display.print((pinCounts[1] * 1000) / debounceSamples);
        display.print(" "); // JOY_DOWN (pin 1)
        display.print((pinCounts[5] * 1000) / debounceSamples);
        display.print(" "); // JOY_LEFT (pin 5)
        display.print((pinCounts[6] * 1000) / debounceSamples);
        display.print(" "); // JOY_RIGHT (pin 6)
        display.print((pinCounts[2] * 1000) / debounceSamples); // JOY_FIRE (pin 2)
        display.display();
        delay(40);
    }

    if (currentInput != lastInput) {
        lastInput = currentInput;
        sendKeystrokes();
    }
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
        //attachInterrupt(digitalPinToInterrupt(pin), readPins, CHANGE);
    }

    displayInitialized = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
    if (displayInitialized) {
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
