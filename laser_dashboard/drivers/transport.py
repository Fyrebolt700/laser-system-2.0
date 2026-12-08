"""Byte transports: a real serial port, or a simulator with the same three methods."""

from __future__ import annotations

from typing import Protocol


class Transport(Protocol):
    def write(self, data: bytes) -> None: ...

    def read(self, timeout: float) -> bytes:
        """Bytes available within `timeout` seconds (may be empty)."""
        ...

    def close(self) -> None: ...


class SerialTransport:
    """pyserial port. DTR is left as the port opens it; open item H2 decides whether to clear it."""

    def __init__(self, port: str, baud: int, dtr: bool | None = None):
        import serial  # imported here so the rest of the driver works without pyserial

        self._ser = serial.Serial()
        self._ser.port = port
        self._ser.baudrate = baud
        self._ser.timeout = 0.05
        if dtr is not None:
            self._ser.dtr = dtr
        self._ser.open()
        self.port = port

    def write(self, data: bytes) -> None:
        self._ser.write(data)
        self._ser.flush()

    def read(self, timeout: float) -> bytes:
        self._ser.timeout = timeout
        n = self._ser.in_waiting
        return self._ser.read(n if n else 1)

    def reset_input(self) -> None:
        self._ser.reset_input_buffer()

    def close(self) -> None:
        try:
            self._ser.close()
        except Exception:  # noqa: BLE001 - closing a vanished port
            pass


def list_serial_ports() -> list[tuple[str, str]]:
    """(device, description) for every serial port, e.g. ('COM5', 'USB-SERIAL CH340 (COM5)')."""
    try:
        from serial.tools import list_ports
    except ImportError:  # pragma: no cover
        return []
    return [(p.device, p.description or "") for p in sorted(list_ports.comports(), key=lambda p: p.device)]
