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
    bool takesCoordinates;
};

constexpr NamedCommand NAMED_COMMANDS[] = {
    {"BEGIN", DrawCommandType::BEGIN, false},
    {"PU", DrawCommandType::PEN_UP, false},
    {"PD", DrawCommandType::PEN_DOWN, false},
    {"GO", DrawCommandType::GO, true},
    {"DOT", DrawCommandType::DOT, true},
    {"END", DrawCommandType::END, false},
};

constexpr DrawCommand INVALID_COMMAND = {DrawCommandType::INVALID, 0, 0};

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
    DrawCommand command = {named->type, 0, 0};
    if (named->takesCoordinates &&
        !(readCoordinate(rest, command.x) && readCoordinate(rest, command.y))) {
        return INVALID_COMMAND;
    }
    return *skipSpaces(rest) == '\0' ? command : INVALID_COMMAND;
}
