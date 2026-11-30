from tools.joyride_draw.link import StreamResult, stream_commands


class FakePort:
    def __init__(self, responses):
        self.responses = list(responses)
        self.written = []

    def write(self, data: bytes):
        self.written.append(data)

    def readline(self) -> bytes:
        return self.responses.pop(0) if self.responses else b""


def test_stream_sends_lines_and_waits_for_ok():
    port = FakePort([b"ok\r\n"] * 3)
    assert stream_commands(port, ["BEGIN", "GO 1 2", "END"]) == (StreamResult.DONE, "")
    assert port.written == [b"BEGIN\n", b"GO 1 2\n", b"END\n"]


def test_stream_stops_on_aborted():
    port = FakePort([b"ok\r\n", b"aborted\r\n", b"ok\r\n"])
    result, _ = stream_commands(port, ["BEGIN", "GO 1 2", "END"])
    assert result == StreamResult.ABORTED
    assert len(port.written) == 2


def test_stream_stops_on_err():
    port = FakePort([b"err bad command\r\n"])
    assert stream_commands(port, ["BEGIN", "END"]) == (StreamResult.ERROR, "err bad command")


def test_stream_times_out_without_response():
    result, message = stream_commands(FakePort([]), ["BEGIN"])
    assert result == StreamResult.ERROR
    assert message


import pytest
import serial

from tools.joyride_draw.link import ReconnectingPort


class UnpluggedPort(FakePort):
    def __init__(self):
        super().__init__([])
        self.closed = False

    def write(self, data: bytes):
        raise serial.SerialException("write failed: [Errno 6] Device not configured")

    def close(self):
        self.closed = True


def test_reconnecting_port_reopens_after_unplug():
    unplugged = UnpluggedPort()
    replugged = FakePort([b"ok\n"])
    ports = iter([unplugged, replugged])
    port = ReconnectingPort(lambda: next(ports))
    assert stream_commands(port, ["BEGIN 1 2 3 4"]) == (StreamResult.DONE, "")
    assert unplugged.closed
    assert replugged.written == [b"BEGIN 1 2 3 4\n"]


def test_reconnecting_port_gives_up_after_one_retry():
    ports = iter([UnpluggedPort(), UnpluggedPort()])
    port = ReconnectingPort(lambda: next(ports))
    with pytest.raises(serial.SerialException):
        port.write(b"PU\n")


from tools.joyride_draw.link import find_joyride_port, is_joyride


class ProbePort(FakePort):
    def close(self):
        pass


def test_is_joyride_checks_identity_answer():
    port = ProbePort([b"joyride\r\n"])
    assert is_joyride(port)
    assert port.written == [b"ID\n"]
    assert not is_joyride(ProbePort([b"hello\r\n"]))
    assert not is_joyride(ProbePort([]))


def test_find_skips_other_devices():
    answers = {"/dev/cu.usbmodem1": [b"hello\n"], "/dev/cu.usbmodem2": [b"joyride\n"]}
    found = find_joyride_port(list(answers), lambda name: ProbePort(answers[name]))
    assert found == "/dev/cu.usbmodem2"


def test_find_skips_ports_that_cannot_be_opened():
    def open_probe(name):
        if name == "busy":
            raise serial.SerialException("busy")
        return ProbePort([b"joyride\n"])

    assert find_joyride_port(["busy", "free"], open_probe) == "free"


def test_find_returns_none_without_joyride():
    assert find_joyride_port(["a"], lambda name: ProbePort([b"nope\n"])) is None
