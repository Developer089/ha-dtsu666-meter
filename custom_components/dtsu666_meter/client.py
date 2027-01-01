"""Shared Modbus client for setup and polling."""

from pymodbus import FramerType
from pymodbus.client import AsyncModbusTcpClient

from .const import MODBUS_TCP, RTU_OVER_TCP

FRAMERS = {
    MODBUS_TCP: FramerType.SOCKET,
    RTU_OVER_TCP: FramerType.RTU,
}


def create_client(host: str, port: int, framing: str) -> AsyncModbusTcpClient:
    """Select the wire format independently of the gateway's TCP port."""
    return AsyncModbusTcpClient(host, port=port, timeout=5, framer=FRAMERS[framing])
