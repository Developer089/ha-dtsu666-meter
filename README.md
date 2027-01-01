<p align="center">
  <img src="branding/dtsu666_meter.svg" alt="DTSU666 Meter" width="120" height="120">
</p>

# DTSU666 Energy Meter — Home Assistant integration (Modbus TCP and RTU over TCP)

[![SolarML pilot](https://img.shields.io/badge/SolarML-join%20the%20pilot-F7B500.svg)](https://solarml.cz/en/pilot?utm_source=github&utm_medium=readme&utm_campaign=dtsu666)

Home Assistant integration that reads a **CHINT DTSU666 / DTSU666-H** three-phase
energy meter over **Modbus TCP** or **Modbus RTU over TCP**
(default Modbus port `502`, slave/unit ID `4`).

It exposes 28 sensors (voltages, currents, active/reactive/apparent power per
phase and total, power factor, frequency, and import/export energy counters)
ready for the Home Assistant **Energy Dashboard**.

> The register map is **not guessed**: it was verified against a physical
> CHINT DTSU666 and cross-checked against `lmatula/ha_chint_pm`,
> `elfabriceu/DTSU666-Modbus` and the CHINT manual.

## Smarter control with SolarML (pilot program)

SolarML is an add-on for Home Assistant that plans and controls your battery, inverter, EV charger and water heating from the PV forecast, your household consumption and electricity prices. It uses a meter at the grid connection point to plan the battery and to keep the load within your circuit breakers. SolarML reads a DTSU666 itself, over MQTT (in use on a real installation) or Modbus TCP (register template not yet verified on a real meter), not through this integration's entities; do not let both poll the same Modbus gateway. This integration stays fully usable without SolarML.

We're looking for pilot testers with a grid meter such as the DTSU666. **[Join the pilot →](https://solarml.cz/en/pilot?utm_source=github&utm_medium=readme&utm_campaign=dtsu666)**

## Two ways to install

### A) Custom integration (recommended) — UI config, robust

1. Copy `custom_components/dtsu666_meter/` into your HA `config/custom_components/`
   (or add this repo as a HACS custom repository, category *Integration*).
   HACS custom repository URL: `https://github.com/Developer089/ha-dtsu666-meter`
2. Restart Home Assistant.
3. **Settings → Devices & Services → Add Integration → "DTSU666"**.
4. Enter the host, TCP port, slave ID and polling interval. Choose the protocol
   according to the gateway mode. Setup reads the meter before creating the entry.

- **Modbus TCP** (default for existing and new entries) for a native TCP
  meter or a gateway that translates Modbus TCP to RTU.
- **Modbus RTU over TCP** for a transparent serial server such as the
  Waveshare RS485 TO ETH in TCP Server mode. Match the gateway's serial
  settings to the meter. Use the gateway's listening port even if it is
  502. The port number alone does not identify the protocol.

Defaults: port `502`, slave ID `4`, scan interval `1 s`. The scan interval
accepts decimals and can go as low as **0.2 s (200 ms)** (max `600 s`); it can
be changed later via the integration's **Configure** (options) button.

> Very low intervals only make sense over direct/fast Modbus TCP. Behind a
> 9600-baud RS485-to-TCP gateway one full read cycle (4 register blocks) takes
> longer than 200 ms, so the effective rate is capped by the link, not the
> setting — a too-aggressive interval just queues reads.

### B) YAML package (no Python, built-in `modbus`)

Copy `yaml_package/dtsu666_modbus.yaml` into `config/packages/`, enable packages
in `configuration.yaml`:

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Edit host/port/slave at the top of the file and restart. Fewer features (no UI,
no graceful per-block degradation) but zero custom code.

## Register map (FC03 holding, FLOAT32, big-endian byte+word, no swap)

| Quantity | Address | Scale | Unit |
|---|---|---|---|
| Voltage L1-L2 / L2-L3 / L3-L1 | 0x2000 / 0x2002 / 0x2004 | ×0.1 | V |
| Voltage L1 / L2 / L3 | 0x2006 / 0x2008 / 0x200A | ×0.1 | V |
| Current L1 / L2 / L3 | 0x200C / 0x200E / 0x2010 | ×0.001 | A |
| Active power total / L1 / L2 / L3 | 0x2012 / 0x2014 / 0x2016 / 0x2018 | ×0.1 | W |
| Reactive power total / L1 / L2 / L3 | 0x201A / 0x201C / 0x201E / 0x2020 | ×0.1 | var |
| Apparent power total / L1 / L2 / L3 | 0x2022 / 0x2024 / 0x2026 / 0x2028 | ×0.1 | VA |
| Power factor total / L1 / L2 / L3 | 0x202A / 0x202C / 0x202E / 0x2030 | ×0.001 | – |
| Frequency | 0x2044 | ×0.01 | Hz |
| Energy imported | 0x401E, or 0x101E | ×1 | kWh |
| Energy exported | 0x4028, or 0x1028 | ×1 | kWh |

The energy counters are at different addresses depending on the meter version.
The integration reads 0x401E / 0x4028 and switches to 0x101E / 0x1028 when the
meter returns no usable counters there in three polls in a row. In that case the
energy sensors appear a little later after a restart.

Negative `Active power total` = export to grid. The integration reads the map in
4 contiguous blocks per cycle; a single failing block degrades only its own
sensors instead of taking the whole device offline.

## Energy Dashboard

`energy_import_total` and `energy_export_total` are `device_class: energy`,
`state_class: total_increasing`, kWh — add them as **Grid consumption** and
**Return to grid** in *Settings → Dashboards → Energy*.

## Requirements

- Home Assistant 2024.12+ (uses `entry.runtime_data`, `OptionsFlow` without
  passing the entry, modern typing).
- `pymodbus` 3.9 or newer (3.x) — Home Assistant ships its own pinned version; the
  integration decodes FLOAT32 with `struct` so it does not depend on the
  pymodbus payload/converter API that changed across 3.x versions.

## Troubleshooting

- **Cannot connect**: verify host/port and that the slave/unit ID matches the
  meter (this integration defaults to `4`; other installs commonly use `1` or
  `11`). Only one Modbus master can talk to the gateway at a time.
- **Nonsensical values**: would indicate a word-order mismatch — this map is
  big-endian word order, confirmed against the physical meter; no `swap`.
- Enable debug logging:

```yaml
logger:
  logs:
    custom_components.dtsu666_meter: debug
```

## Icon

The integration ships its icon in `custom_components/dtsu666_meter/brand/`.
Home Assistant 2026.3 and newer shows it; older versions show a generic
placeholder. The mark is an original one, not the CHINT logo. See
[`branding/README.md`](branding/README.md).

## License

MIT — see `LICENSE`.
