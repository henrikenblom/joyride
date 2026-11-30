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
