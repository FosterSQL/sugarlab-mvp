"""Pruebas unitarias para SerialTransport y reensamblado de líneas seriales."""

from __future__ import annotations

from collections import deque
from typing import Iterable

import pytest

from sugarlab import transport as transport_module
from sugarlab.transport import SerialTransport, TransportError


class _FakeSerial:
    """Mock mínimo de serial.Serial con entregas fragmentadas controladas."""

    def __init__(self, chunks: Iterable[bytes] = ()) -> None:
        self._chunks: deque[bytes] = deque(chunks)
        self.is_open: bool = True
        self.timeout: float = 0.5
        self.write_timeout: float = 1.0
        self.written: list[bytes] = []
        self.flush_calls: int = 0
        self.reset_input_calls: int = 0
        self.read_calls: int = 0

    @property
    def in_waiting(self) -> int:
        if self._chunks and self._chunks[0]:
            return len(self._chunks[0])
        return 0

    def reset_input_buffer(self) -> None:
        self.reset_input_calls += 1

    def write(self, data: bytes) -> int:
        self.written.append(data)
        return len(data)

    def flush(self) -> None:
        self.flush_calls += 1

    def read(self, size: int = 1) -> bytes:
        del size
        self.read_calls += 1
        if not self._chunks:
            return b""
        return self._chunks.popleft()

    def close(self) -> None:
        self.is_open = False


def _open_mocked_transport(
    monkeypatch: pytest.MonkeyPatch, chunks: Iterable[bytes]
) -> tuple[SerialTransport, _FakeSerial]:
    fake = _FakeSerial(chunks)
    monkeypatch.setattr(transport_module.serial, "Serial", lambda **kwargs: fake)
    tr = SerialTransport(port="COM6")
    tr.open()
    return tr, fake


def test_readline_reassembles_fragmented_frame_within_single_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tr, _ = _open_mocked_transport(
        monkeypatch,
        [
            b"2",
            b"2.12.2026 08:14;  -0.03; -0.010;  21.41; 200.0;589.44;-0.5;\r\n",
        ],
    )
    try:
        line = tr.readline(timeout=0.2)
        assert line == "22.12.2026 08:14;  -0.03; -0.010;  21.41; 200.0;589.44;-0.5;"
    finally:
        tr.close()


def test_readline_never_emits_partial_fragment_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tr, fake = _open_mocked_transport(monkeypatch, [b"2"])
    try:
        # Expira el timeout con solo b"2": debe devolver None y conservar b"2" en buffer.
        first = tr.readline(timeout=0.03)
        assert first is None

        # Llega el resto de la trama en la siguiente llamada a readline().
        fake._chunks.append(
            b"2.12.2026 08:14;  -0.03; -0.010;  21.41; 200.0;589.44;-0.5;\r\n"
        )
        second = tr.readline(timeout=0.1)
        assert second == "22.12.2026 08:14;  -0.03; -0.010;  21.41; 200.0;589.44;-0.5;"
    finally:
        tr.close()


def test_readline_supports_standalone_cr_line_ending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tr, _ = _open_mocked_transport(monkeypatch, [b"882.60\r"])
    try:
        line = tr.readline(timeout=0.1)
        assert line == "882.60"
    finally:
        tr.close()


def test_readline_handles_multiple_lines_in_single_chunk_without_extra_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tr, fake = _open_mocked_transport(monkeypatch, [b"589.44\r\n882.60\r\n"])
    try:
        first = tr.readline(timeout=0.1)
        reads_after_first = fake.read_calls
        second = tr.readline(timeout=0.1)

        assert first == "589.44"
        assert second == "882.60"
        assert fake.read_calls == reads_after_first
    finally:
        tr.close()


def test_open_resets_input_buffer_and_write_flushes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tr, fake = _open_mocked_transport(monkeypatch, [])
    try:
        assert fake.reset_input_calls == 1
        tr.write(b"x")
        assert fake.written == [b"x"]
        assert fake.flush_calls == 1
    finally:
        tr.close()

    with pytest.raises(TransportError):
        tr.write(b"n")


def test_readline_overflow_protection(monkeypatch: pytest.MonkeyPatch) -> None:
    oversized = b"A" * 5000
    tr, _ = _open_mocked_transport(monkeypatch, [oversized])
    try:
        line = tr.readline(timeout=0.1)
        assert line == "A" * 5000
    finally:
        tr.close()
