from enum import Enum

from serial.tools import list_ports

RESPONSE_OK = "ok"
RESPONSE_ABORTED = "aborted"


class StreamResult(Enum):
    DONE = "done"
    ABORTED = "aborted"
    ERROR = "error"


def find_joyride_port() -> str | None:
    for port in list_ports.comports():
        if "usbmodem" in port.device:
            return port.device
    return None


def send_line(port, line: str) -> str:
    port.write(f"{line}\n".encode())
    return port.readline().decode(errors="replace").strip()


def stream_commands(port, commands: list[str]) -> tuple[StreamResult, str]:
    for command in commands:
        response = send_line(port, command)
        if response == RESPONSE_ABORTED:
            return StreamResult.ABORTED, ""
        if response != RESPONSE_OK:
            return StreamResult.ERROR, response or "no response from the joyride"
    return StreamResult.DONE, ""
