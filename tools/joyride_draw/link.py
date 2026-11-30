from enum import Enum
from typing import Callable

import serial

from serial.tools import list_ports

RESPONSE_OK = "ok"
RESPONSE_ABORTED = "aborted"
IDENTIFY_REQUEST = b"ID\n"
DEVICE_ID = b"joyride"
PROBE_TIMEOUT_SECONDS = 1


class StreamResult(Enum):
    DONE = "done"
    ABORTED = "aborted"
    ERROR = "error"


def usbmodem_ports() -> list[str]:
    return [port.device for port in list_ports.comports() if "usbmodem" in port.device]


def open_probe_port(name: str):
    return serial.Serial(name, 115200, timeout=PROBE_TIMEOUT_SECONDS)


def is_joyride(port) -> bool:
    port.write(IDENTIFY_REQUEST)
    return port.readline().strip() == DEVICE_ID


def probe(name: str, open_probe: Callable[[str], object]) -> bool:
    try:
        port = open_probe(name)
    except (serial.SerialException, OSError):
        return False
    try:
        return is_joyride(port)
    except (serial.SerialException, OSError):
        return False
    finally:
        port.close()


def find_joyride_port(candidates: list[str] | None = None,
                      open_probe: Callable[[str], object] = open_probe_port) -> str | None:
    names = usbmodem_ports() if candidates is None else candidates
    return next((name for name in names if probe(name, open_probe)), None)


class ReconnectingPort:
    def __init__(self, open_port: Callable[[], object]):
        self.open_port = open_port
        self.port = open_port()

    def reconnect(self) -> None:
        try:
            self.port.close()
        except (serial.SerialException, OSError):
            pass
        self.port = self.open_port()

    def write(self, data: bytes) -> None:
        try:
            self.port.write(data)
        except (serial.SerialException, OSError):
            self.reconnect()
            self.port.write(data)

    def readline(self) -> bytes:
        return self.port.readline()


def send_line(port, line: str) -> str:
    port.write(f"{line}\n".encode())
    return port.readline().decode(errors="replace").strip()


def query_status(port) -> tuple[str, str]:
    parts = send_line(port, "STATUS").split()
    if len(parts) != 2:
        return "", ""
    return parts[0], parts[1]


def stream_commands(port, commands: list[str]) -> tuple[StreamResult, str]:
    for command in commands:
        response = send_line(port, command)
        if response == RESPONSE_ABORTED:
            return StreamResult.ABORTED, ""
        if response != RESPONSE_OK:
            return StreamResult.ERROR, response or "no response from the joyride"
    return StreamResult.DONE, ""
