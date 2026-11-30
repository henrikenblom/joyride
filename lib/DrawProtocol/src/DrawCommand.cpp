#include "DrawCommand.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

namespace {

constexpr size_t MAX_NAME_LENGTH = 8;

struct NamedCommand {
    const char *name;
    DrawCommandType type;
    uint8_t argumentCount;
};

constexpr NamedCommand NAMED_COMMANDS[] = {
    {"BEGIN", DrawCommandType::BEGIN, 4},
    {"PU", DrawCommandType::PEN_UP, 0},
    {"PD", DrawCommandType::PEN_DOWN, 0},
    {"GO", DrawCommandType::GO, 2},
    {"DOT", DrawCommandType::DOT, 2},
    {"KEY", DrawCommandType::KEY, 1},
    {"END", DrawCommandType::END, 0},
    {"ARM", DrawCommandType::ARM, 0},
    {"DISARM", DrawCommandType::DISARM, 0},
};

constexpr uint8_t MAX_ARGUMENTS = 4;
constexpr DrawCommand INVALID_COMMAND = {DrawCommandType::INVALID, 0, 0, 0, 0};

const char *skipSpaces(const char *text) {
    while (isspace(static_cast<unsigned char>(*text))) {
        ++text;
    }
    return text;
}

const char *readName(const char *text, char *name) {
    size_t length = 0;
    while (*text && !isspace(static_cast<unsigned char>(*text))) {
        if (length == MAX_NAME_LENGTH) {
            return nullptr;
        }
        name[length++] = *text++;
    }
    name[length] = '\0';
    return text;
}

const NamedCommand *findNamedCommand(const char *name) {
    for (const NamedCommand &command : NAMED_COMMANDS) {
        if (strcasecmp(command.name, name) == 0) {
            return &command;
        }
    }
    return nullptr;
}

bool readCoordinate(const char *&text, int16_t &value) {
    text = skipSpaces(text);
    char *end = nullptr;
    const long parsed = strtol(text, &end, 10);
    if (end == text || parsed < INT16_MIN || parsed > INT16_MAX) {
        return false;
    }
    if (*end && !isspace(static_cast<unsigned char>(*end))) {
        return false;
    }
    value = static_cast<int16_t>(parsed);
    text = end;
    return true;
}

bool hasValidScreen(const DrawCommand &command) {
    return command.type != DrawCommandType::BEGIN || (command.width > 0 && command.height > 0);
}

}

DrawCommand parseDrawCommand(const char *line) {
    char name[MAX_NAME_LENGTH + 1];
    const char *rest = readName(skipSpaces(line), name);
    if (rest == nullptr) {
        return INVALID_COMMAND;
    }
    const NamedCommand *named = findNamedCommand(name);
    if (named == nullptr) {
        return INVALID_COMMAND;
    }
    int16_t arguments[MAX_ARGUMENTS] = {};
    for (uint8_t index = 0; index < named->argumentCount; ++index) {
        if (!readCoordinate(rest, arguments[index])) {
            return INVALID_COMMAND;
        }
    }
    if (*skipSpaces(rest) != '\0') {
        return INVALID_COMMAND;
    }
    const DrawCommand command = {named->type, arguments[0], arguments[1], arguments[2], arguments[3]};
    return hasValidScreen(command) ? command : INVALID_COMMAND;
}

bool isQuery(const char *line, const char *name) {
    char lineName[MAX_NAME_LENGTH + 1];
    const char *rest = readName(skipSpaces(line), lineName);
    return rest != nullptr && strcasecmp(lineName, name) == 0 && *skipSpaces(rest) == '\0';
}
