"""DataUpdateCoordinator: polls the DTSU666 over Modbus TCP or RTU over TCP."""

from __future__ import annotations

import logging
import math
import struct
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from pymodbus.exceptions import ModbusException

from .client import create_client
from .const import (
    CONF_FRAMING,
    MODBUS_TCP,
    DOMAIN,
    ENERGY_MAP_MAX_MISSES,
    ENERGY_MAPS,
    FIELD_MAP,
    REGISTER_BLOCKS,
    EnergyMap,
    RegisterBlock,
)

_LOGGER = logging.getLogger(__name__)


def _decode_float32(registers: list[int], offset: int) -> float:
    """Decode a big-endian (byte + word) IEEE-754 FLOAT32 from two registers.

    Done with struct rather than pymodbus' convert_from_registers so the code
    is immune to the payload/converter API churn across pymodbus 3.x.
    Matches the byte/word order verified against the physical meter.
    """
    hi, lo = registers[offset], registers[offset + 1]
    return struct.unpack(">f", struct.pack(">HH", hi, lo))[0]


class Dtsu666Coordinator(DataUpdateCoordinator[dict[str, float]]):
    """Reads every register block once per ``scan_interval``."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        host: str,
        port: int,
        slave_id: int,
        scan_interval: float,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=timedelta(seconds=scan_interval),
        )
        self._host = host
        self._port = port
        self._slave_id = slave_id
        self._client = create_client(
            host, port, config_entry.data.get(CONF_FRAMING, MODBUS_TCP)
        )
        self._energy_map: EnergyMap | None = None  # set once a map has worked
        self._energy_misses = 0
        self._last_energy: dict[str, float] = {}

    async def _read_holding(self, address: int, count: int):
        """Read holding registers, tolerating the slave/device_id kwarg rename
        across pymodbus versions (3.9 used ``slave=``, 3.11 ``device_id=``)."""
        try:
            return await self._client.read_holding_registers(
                address, count=count, device_id=self._slave_id
            )
        except TypeError:
            return await self._client.read_holding_registers(
                address, count=count, slave=self._slave_id
            )

    async def _read_block(self, block: RegisterBlock) -> list[int] | None:
        """Read one block; None if it failed or holds no real reading."""
        try:
            # pymodbus closes the socket after a request that got no answer.
            if not self._client.connected:
                await self._client.connect()
            rr = await self._read_holding(block.address, block.count)
        except (ModbusException, ConnectionError, OSError) as err:
            _LOGGER.debug("Block 0x%04X read error: %s", block.address, err)
            return None
        if rr.isError() or len(rr.registers) < block.count:
            _LOGGER.debug("Block 0x%04X bad response: %s", block.address, rr)
            return None
        return rr.registers

    async def _read_energy_map(self, energy_map: EnergyMap) -> dict[str, float]:
        """Read both counters from one map; empty if they are not usable."""
        raw: dict[int, list[int]] = {}
        for block in energy_map.blocks:
            regs = await self._read_block(block)
            if regs is None:
                return {}
            raw[block.address] = regs
        data = {
            key: round(_decode_float32(raw[address], offset), 3)
            for key, (address, offset) in energy_map.fields.items()
        }
        # One counter may be zero (no export yet). Both at zero is a
        # converter/comm glitch or a meter without these registers.
        if not all(map(math.isfinite, data.values())) or not any(data.values()):
            return {}
        return data

    async def _read_energy(self) -> dict[str, float]:
        """Read the energy counters, finding out which map the meter uses."""
        energy_map = self._energy_map or ENERGY_MAPS[0]
        data = await self._read_energy_map(energy_map)
        if not data and self._energy_map is None:
            self._energy_misses += 1
            if self._energy_misses >= ENERGY_MAP_MAX_MISSES:
                self._energy_misses = 0
                energy_map = ENERGY_MAPS[1]
                data = await self._read_energy_map(energy_map)
        if data and self._energy_map is None:
            self._energy_map = energy_map
            _LOGGER.debug(
                "Energy counters found at 0x%04X", energy_map.blocks[0].address
            )
        # A counter never returns to zero. Publishing such a glitch would make
        # the statistics count the whole meter reading again.
        data = {
            key: value
            for key, value in data.items()
            if value or not self._last_energy.get(key)
        }
        self._last_energy.update(data)
        return data

    async def _async_update_data(self) -> dict[str, float]:
        try:
            if not self._client.connected:
                await self._client.connect()
            if not self._client.connected:
                raise UpdateFailed(
                    f"Cannot connect to DTSU666 at {self._host}:{self._port}"
                )

            raw_blocks: dict[int, list[int]] = {}
            failures = 0
            for block in REGISTER_BLOCKS:
                regs = await self._read_block(block)
                # All-zero block = converter/comm glitch, not a real reading.
                if regs is None or not any(regs):
                    failures += 1
                    continue
                raw_blocks[block.address] = regs

            if not raw_blocks:
                raise UpdateFailed("All register blocks failed to read")

            data: dict[str, float] = {}
            for key, (block_addr, offset, scale) in FIELD_MAP.items():
                regs = raw_blocks.get(block_addr)
                if regs is None or offset + 2 > len(regs):
                    continue
                try:
                    data[key] = round(_decode_float32(regs, offset) * scale, 3)
                except (struct.error, IndexError):
                    continue

            data.update(await self._read_energy())

            if failures:
                _LOGGER.debug("%d/%d blocks failed this cycle",
                              failures, len(REGISTER_BLOCKS))
            return data

        except ModbusException as err:
            raise UpdateFailed(f"Modbus exception: {err}") from err
        except (ConnectionError, OSError) as err:
            raise UpdateFailed(f"Connection error: {err}") from err

    async def async_shutdown(self) -> None:
        """Close the Modbus socket on unload."""
        self._client.close()
        await super().async_shutdown()
