# CLAUDE.md — AI Assistant Guide for cineup IO 8

## Project Overview

**Repository**: `cineup/cineup-io`
**Language**: C++ (Arduino framework) + HTML/CSS/JavaScript (Web-Interface)
**Build System**: PlatformIO
**License**: MIT
**Domain**: Cinema relay automation — part of the CineUp ecosystem

Firmware for the **Waveshare ESP32-S3-ETH-8DI-8RO** / **ESP32-S3-POE-ETH-8DI-8RO** module. Controls 8 relay outputs (via TCA9554 I2C expander) and monitors 8 digital inputs. Supports Ethernet (W5500), WiFi (AP/STA), web interface, TCP command protocol, and OTA firmware updates. Used for cinema infrastructure automation (lighting, curtains, projector control, audio routing).

**Product names:** main module = **cineup IO 8**, Modbus extension = **cineup X8**
(8 relays) / **cineup X6** (6 relays). Default hostname / AP SSID = `cineup-io`,
printed on the device label (`http://cineup-io.local`), so do not change
`DEFAULT_HOSTNAME`. mDNS service type = `_cineup-io._tcp` (used by the
cineup TMS for discovery; `_cinerelais._tcp` up to FW 1.1.7). Formerly "CineRelais"
(repo `cinerelais_modul`); only the localStorage key `cinerelais_lang` keeps the old name.

## Repository Structure

```
cineup-io/
├── CLAUDE.md              # This file — AI assistant guide
├── README.md              # Project documentation (German)
├── README_EN.md           # Project documentation (English)
├── .github/workflows/
│   └── release.yml        # CI: build + GitHub Release on push to main
├── LICENSE                # MIT License
├── platformio.ini         # PlatformIO build configuration
├── scripts/
│   └── gzip_fs.py         # Pre-script: builds LittleFS image from gzipped data/
├── src/
│   ├── config.h           # Pin definitions, defaults, NetworkConfig struct
│   └── main.cpp           # Main firmware (~940 lines)
└── data/
    └── index.html         # Single-page web interface (LittleFS)
```

## Development Setup

### Prerequisites

- [PlatformIO](https://platformio.org/) CLI or IDE plugin
- USB-C cable for initial flash
- Waveshare ESP32-S3-ETH-8DI-8RO or ESP32-S3-POE-ETH-8DI-8RO board

### Build & Flash

```bash
# Compile firmware
pio run

# Upload firmware via USB
pio run -t upload

# Upload web interface (LittleFS filesystem)
pio run -t uploadfs

# Serial monitor (115200 baud)
pio device monitor
```

### PlatformIO Configuration

- **Platform**: espressif32
- **Board**: esp32-s3-devkitc-1 (240MHz)
- **Framework**: Arduino
- **Filesystem**: LittleFS, board default 8MB layout (`default_8MB.csv`: 2× 3.3MB app, 1.5MB LittleFS)
- **Extra script**: `pre:scripts/gzip_fs.py` — `buildfs`/`uploadfs` use a gzipped
  copy of `data/` (`.pio/build/<env>/data_gz/`, html/css/js/svg → `*.gz` only;
  index.html 174 KB → ~30 KB). The web server sends `index.html.gz` with
  `Content-Encoding: gzip`, ETag (gzip CRC) and `Cache-Control: no-cache`, and
  answers a matching `If-None-Match` with 304. `data/` stays uncompressed.
- **Build flags**: `CORE_DEBUG_LEVEL=3`, `ARDUINO_USB_CDC_ON_BOOT=1`, `ELEGANTOTA_USE_ASYNC_WEBSERVER=1` (no PSRAM enabled)

**Hardware vs. build config:** the board's module is an ESP32-S3-WROOM-1U-N16R8
(16MB flash, 8MB octal PSRAM), but the build still uses the devkitc-1 defaults
(8MB flash, no PSRAM). Works fine, see *Planned: 16MB flash / PSRAM* below.

### Dependencies (lib_deps)

| Library | Version | Purpose |
|---------|---------|---------|
| ArduinoJson | ^7.0.0 | JSON serialization for config and API |
| ElegantOTA | ^3.1.0 | Over-the-air firmware updates |
| AsyncTCP (mathieucarbou) | ^3.2.14 | Async TCP server for command protocol |
| ESPAsyncWebServer (mathieucarbou) | ^3.4.5 | Async HTTP server for web interface and REST API |
| Adafruit NeoPixel | ^1.12.0 | RGB LED (WS2812) status indicator |

**Note:** Uses `mathieucarbou` forks of AsyncTCP/ESPAsyncWebServer for Arduino Core 3.x compatibility. Build flag `-DELEGANTOTA_USE_ASYNC_WEBSERVER=1` required for ElegantOTA.

## Architecture

### Hardware Abstraction (`src/config.h`)

**Digital Inputs** (DI1-DI8): GPIOs 4, 5, 6, 7, 8, 9, 10, 11 — optocoupler isolated, active LOW with internal pull-up

**Relay Outputs** (RO1-RO8): Controlled via **TCA9554 I2C I/O Expander** at address 0x20
- I2C SDA: GPIO 42
- I2C SCL: GPIO 41
- TCA9554 pins P0-P7 → Relays CH1-CH8

**Ethernet** (W5500 via SPI):
- SCLK: GPIO 15
- MOSI: GPIO 13
- MISO: GPIO 14
- CS: GPIO 16
- INT: GPIO 12
- RST: Not connected (-1)

**Additional Peripherals**:
- RS485: TX=GPIO17, RX=GPIO18 (reserved for Modbus extension)
- RGB LED (WS2812): GPIO 38
- Buzzer: GPIO 46

### Firmware Components (`src/main.cpp`)

The firmware is a single-file monolith with these logical sections:

| Section | Description |
|---------|-------------|
| Includes & globals | Libraries, state arrays, config, LED state machine |
| `setup()` | Init LittleFS, config, pins, I2C, LED, Ethernet, WiFi, NTP, servers |
| `loop()` | Poll inputs, update pulses, update LED, WiFi reconnect, ElegantOTA tick |
| TCA9554 driver | `tca9554Init()`, `tca9554Read()`, `tca9554Write()`, `tca9554WriteAll()` |
| Config management | `loadConfig()` / `saveConfig()` — JSON on LittleFS (`/config.json`) |
| Hardware setup | `setupPins()`, `setupI2C()`, `setupLED()`, `setupEthernet()`, `setupWiFi()`, `setupNTP()` |
| Network events | `WiFiEvent()` — handles ETH and WiFi state changes, updates LED |
| Relay control | `setRelay()`, `setAllRelays()`, `pulseRelay()`, `pulseAllRelays()`, `updatePulses()` |
| LED control | `updateLED()`, `ledFlash()`, `ledCommandReceived()`, `ledRelayActivity()`, `updateLedBackgroundState()` |
| Status JSON | `getStatusJSON()` — combined relay/input/network/WiFi/LED state |
| TCP server | Async TCP on configurable port, text command protocol |
| Web server | AsyncWebServer on port 80, REST API endpoints, ElegantOTA with LED callbacks |

### TCP Command Protocol (default port 5000)

```
r<1-8>_on          → Turn relay on
r<1-8>_off         → Turn relay off
r<1-8>_pulse       → Pulse relay (default duration)
r<1-8>_pulse_<ms>  → Pulse relay for <ms> milliseconds
all_on             → Turn all relays on
all_off            → Turn all relays off
all_pulse          → Pulse all relays (default duration)
all_pulse_<ms>     → Pulse all relays for <ms> milliseconds
status             → JSON status response
help               → Command list
```

Commands are case-insensitive (lowercased on receive). Responses prefixed with `OK:` or `ERROR:`.

### REST API (port 80)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/status` | GET | Full status JSON (relays, inputs, Ethernet, WiFi, TCA9554, uptime) |
| `/api/config` | GET | Current configuration JSON |
| `/api/config` | POST | Save configuration (form data) |
| `/api/relay` | POST | Control single relay (params: `relay`, `state`, `duration`) |
| `/api/relays` | POST | Control all relays (params: `state`, `duration`) |
| `/api/restart` | POST | Restart ESP32 |
| `/api/log` | GET | Command log (last 50 entries, newest first) |
| `/update` | GET | ElegantOTA update page |

### Web Interface (`data/index.html`)

Single-page application with dark theme. German UI labels. Features:
- 4x2 grid of relay toggle buttons (click = toggle, right-click = pulse)
- 4x2 grid of digital input status indicators
- Ethernet configuration (DHCP toggle, static IP fields, hostname)
- WiFi configuration (enable/disable, AP settings, STA settings with DHCP/static IP)
- TCP port and pulse duration settings
- System info (Ethernet status/IP, WiFi STA/AP status, TCA9554 status, uptime)
- Device restart button
- OTA firmware update link

Polls `/api/status` every 2 seconds. Uses `FormData` for POST requests. System fonts (no external dependencies).

### Configuration Persistence

Stored as `/config.json` on LittleFS. Fields:

| Field | Type | Default |
|-------|------|---------|
| `hostname` | string | `cineup-io` (= `DEFAULT_HOSTNAME`) |
| `tcpPort` | uint16 | `5000` |
| `pulseDuration` | uint16 | `500` (ms) |
| `ethEnabled` | bool | `true` |
| `ethDHCP` | bool | `true` |
| `ethIP` | string | `192.168.1.100` |
| `ethGateway` | string | `192.168.1.1` |
| `ethSubnet` | string | `255.255.255.0` |
| `ethDNS` | string | `8.8.8.8` |
| `wifiEnabled` | bool | `true` |
| `wifiAPEnabled` | bool | `true` |
| `wifiSSID` | string | `""` (empty = no STA) |
| `wifiPassword` | string | `""` |
| `wifiAPPassword` | string | `""` (empty = open AP) |
| `wifiDHCP` | bool | `true` |
| `wifiIP` | string | `192.168.4.100` |
| `wifiGateway` | string | `192.168.4.1` |
| `wifiSubnet` | string | `255.255.255.0` |
| `wifiDNS` | string | `8.8.8.8` |
| `ledEnabled` | bool | `true` |
| `ledBrightness` | uint8 | `51` (20% of 255) |
| `ntpEnabled` | bool | `true` |
| `ntpServer` | string | `pool.ntp.org` |
| `ntpTimezone` | string | `CET-1CEST,M3.5.0,M10.5.0/3` |
| `relayLabels` | string[8] | `["", ...]` |
| `inputLabels` | string[8] | `["", ...]` |
| `modbusEnabled` | bool | `false` |
| `modbusAddress` | uint8 | `1` (valid 1-247) |
| `modbusRelayCount` | uint8 | `8` (valid 1-8) |
| `modbusLabels` | string[8] | `["", ...]` |
| `inputRelayMap` | uint8[8] | `[0, ...]` (0 = no mapping) |
| `inputTcpMode` | uint8[8] | `[0, ...]` (0 = disabled) |
| `inputTcpHost` | string[8] | `["", ...]` |
| `inputTcpPort` | uint16[8] | `[0, ...]` |
| `inputTcpCommand` | string[8] | `["", ...]` |
| `inputTcpDevice` | uint8[8] | `[0, ...]` |
| `inputTcpFunction` | uint8[8] | `[0, ...]` |

Defaults live in the `Config config = {...}` initializer in `src/main.cpp`; the
hostname default comes from `DEFAULT_HOSTNAME` in `src/config.h`.

**Note on Ethernet field names:** the stored keys are `ethDHCP` / `ethIP` /
`ethGateway` / `ethSubnet` / `ethDNS`, but the `POST /api/config` form
parameters for the same values are still named `useDHCP` / `staticIP` /
`gateway` / `subnet` / `dns`.

**Hostname sanitizing:** `sanitizeHostname()` normalizes the hostname on
`POST /api/config` and in `loadConfig()` — letters, digits and hyphens only
(RFC 952/1123), everything else collapses into a single `-`, leading/trailing
hyphens are trimmed, max 31 chars. An empty or otherwise unusable value falls
back to `DEFAULT_HOSTNAME`, so the SoftAP never gets an empty SSID. The
hostname is used for the AP SSID, the DHCP hostname (Ethernet + WiFi) and
mDNS (`<hostname>.local`).

**Backup (web UI):** export = `GET /api/config` + `language`, saved as
`<hostname>_backup_<YYYY-MM-DD>.json`; import re-POSTs every field to
`/api/config` and restarts. WiFi passwords are never exported (API returns them
empty) and empty password fields are skipped on import; `tcpDevices` (firmware
presets) and `ethEnabled` (no POST handler, no UI) are not restored.

Network changes require device restart to take effect.

### NTP Time Synchronization

- **Default**: NTP enabled with `pool.ntp.org` server
- **Timezone**: POSIX TZ format (default: Europe/Berlin)
- **Offline mode**: If NTP sync fails, timestamps show uptime instead
- **Status**: Shown in web interface System Info and `/api/status`

### Health Check (Self-Test + Auto-Reboot)

`healthCheckTask` (own FreeRTOS task, low priority, core 1) starts 2 min after boot
and runs every 60 s (`HEALTH_*` defines in `src/config.h`):

- **TCP probe**: loopback connect to `127.0.0.1:<tcpPort>`, sends `help`, expects a
  reply within 3 s. Only counts towards a reboot after it has succeeded once since
  boot (prevents reboot loops if loopback can never work). Loopback clients bypass
  the 8-client limit and are not tracked in `tcpClients` / not logged.
- **Heap**: largest free internal block < `HEALTH_MIN_HEAP_BLOCK` (8 KB).
- **loop() stall**: no `loop()` iteration for 30 s (`loopHeartbeat`).

The stall check reads `loopHeartbeat` **before** `millis()` and compares signed —
reading it afterwards let a concurrent `loop()` update make it newer than "now"
and the unsigned difference wrapped → false `loop` reboot (fixed in FW 1.1.7).

3 consecutive failures → reason stored in `RTC_NOINIT_ATTR` vars, deferred restart via
`restartPending` (direct `ESP.restart()` fallback after 5 s). Exposed in `/api/status`
as `resetReason` (`poweron`/`external`/`software`/`panic`/`watchdog`/`brownout`/...)
and `healthReboot` (`""`/`tcp`/`heap`/`loop`), plus `minFreeHeap` / `maxAllocHeap` (KB).
Shown in the web interface System Info ("Speicher", "Letzter Neustart").

**Loop diagnostics (FW 1.1.7):** `loop()` writes its current step to `loopStageRtc`
(`RTC_NOINIT_ATTR`, survives the software reset). After a `loop` health reboot
`/api/status` reports it as `healthLoopStage`
(`ota`/`pulses`/`modbus`/`inputs`/`wifi`/`ntp`/`led`/`ws`/`idle`).
Also: `loopMaxGap` (ms, longest gap between two `loop()` iterations since boot,
normal 10–20) and `healthRebootCount` (health reboots since power-on).
GUI: System Info "Hauptschleife", stage appended to "Letzter Neustart", count as tooltip.

**Ethernet link diagnostics (FW 1.1.7):** `ethLinkSpeed` (10/100, 0 = no link),
`ethFullDuplex`, `ethAutoNeg` (W5500 PHY) and `ethLinkDowns` (link-down events
since boot) in `/api/status`; GUI: Einstellungen → Netzwerk "ETH Link" (amber for
10 Mbit/s, half duplex or no auto-negotiation) and "Link-Abbrüche".

**AsyncTCP ownership rules** (ESP32Async/AsyncTCP 3.x):
- Server-accepted `AsyncClient`s are owned by us → `delete c` in `onDisconnect`
  (also for clients rejected at the 8-client limit).
- `_error()` calls `onError` **and then** `onDisconnect` → never delete in `onError`.
- TCP command clients use keepalive (`TCP_CLIENT_KEEPALIVE_*`) to drop dead peers;
  idle but alive clients stay connected.

### Command Log

- Circular buffer storing last 50 commands
- Records: timestamp, source IP, command
- Commands logged: TCP commands (except `status`/`help`), Web API relay controls
- Available via `/api/log` endpoint
- Displayed in web interface with auto-refresh every 10s

### WiFi Behavior

- **Default**: WiFi enabled, AP enabled, STA disabled (no SSID configured)
- **AP mode**: SSID = hostname, password from `wifiAPPassword` (min 8 chars for WPA2, empty = open)
- **STA mode**: Connects to configured `wifiSSID`, auto-reconnect every 30s if disconnected
- **AP+STA**: Both can run simultaneously
- WiFi can be completely disabled via `wifiEnabled = false`

### RGB LED Status Indicator

The WS2812 RGB LED on GPIO 38 provides visual feedback:

| Color | Pattern | State |
|-------|---------|-------|
| Green | Solid | Ethernet connected |
| Cyan | Solid | WiFi STA connected |
| Blue | Pulsing | WiFi AP only (no other connection) |
| Red | Fast blink | No network connection (error) |
| Orange | Brief flash | Command received (TCP or Web API) |
| Yellow | Brief flash | Relay activity (follows orange) |
| Purple | Pulsing | OTA update in progress |
| Magenta | Brief flash | Input TCP command sent (outgoing) |

- Flash sequence: Orange (command) → Yellow (relay) provides visual confirmation
- Brightness configurable (0-255, default 51 = 20%)
- Can be disabled via `ledEnabled = false`

## Conventions

### Language

- Project naming and UI: **German** (Relais, Modul, Eingänge, Ausgänge, etc.)
- Code, TCP commands, variables, functions, comments: **English**
- README: **German** (`README.md`) + **English** (`README_EN.md`)

### Code Style

- Arduino/C++ with standard ESP32 patterns
- Section headers with `// ============` block comments
- Global state arrays for relay/input states
- 1-indexed relay numbering in API/protocol (converted to 0-indexed internally)
- `strlcpy()` for safe string copies into fixed-size buffers
- ArduinoJson `JsonDocument` (v7 API, no explicit size)
- TCA9554 uses read-modify-write for single pins, bulk write for all relays

### Git Workflow

- Commits: clear, descriptive messages in imperative mood
- Branch naming: feature branches with descriptive names

## Key Files

| File | Purpose |
|------|---------|
| `src/main.cpp` | Main firmware — all logic in one file |
| `src/config.h` | Hardware pin mapping, I2C/TCA9554 defines, default values, `NetworkConfig` struct |
| `data/index.html` | Web interface SPA — uploaded to LittleFS |
| `platformio.ini` | Build config, dependencies, board settings |
| `README.md` | User documentation (German) |
| `README_EN.md` | User documentation (English) |

## AI Assistant Guidelines

1. **Read before modifying** — Always read existing files before proposing changes
2. **Minimal changes** — Make only the changes requested; avoid unnecessary refactoring
3. **Preserve conventions** — English code, German UI/docs; keep section comment style
4. **Hardware awareness** — This runs on ESP32-S3 (16MB flash on board, build currently uses 8MB layout); consider memory constraints and real-time requirements
5. **TCA9554 relay control** — Relays are NOT direct GPIO; always use `tca9554Write()` or `tca9554WriteAll()`
6. **Safety first** — Relay modules control physical equipment; never bypass safety checks or remove input validation on relay indices (1-8)
7. **Single-file architecture** — `main.cpp` is monolithic by design; don't split into multiple files unless explicitly requested
8. **Async patterns** — Web server and TCP server are async (ESPAsyncWebServer/AsyncTCP); avoid blocking calls in handlers
9. **LittleFS filesystem** — Web files go in `data/`; changes to `data/` require `pio run -t uploadfs`
10. **Pin changes** — Only modify pin assignments in `config.h`; verify against the actual board datasheet
11. **Update this file** — When significant structural changes are made, update CLAUDE.md to reflect the current state

## Hardware Pin Reference (Verified)

| Function | GPIO | Notes |
|----------|------|-------|
| DI1-DI8 | 4, 5, 6, 7, 8, 9, 10, 11 | Optocoupler isolated, active LOW |
| I2C SDA | 42 | TCA9554 for relays |
| I2C SCL | 41 | TCA9554 for relays |
| ETH SCLK | 15 | W5500 SPI |
| ETH MOSI | 13 | W5500 SPI |
| ETH MISO | 14 | W5500 SPI |
| ETH CS | 16 | W5500 SPI |
| ETH INT | 12 | W5500 interrupt |
| RS485 TX | 17 | Reserved for Modbus |
| RS485 RX | 18 | Reserved for Modbus |
| RGB LED | 38 | WS2812 |
| Buzzer | 46 | PWM capable |

## Version Management

Versionen werden in zwei Dateien gepflegt:

| Konstante | Datei | Bedeutung |
|-----------|-------|-----------|
| `FIRMWARE_VERSION` | `src/config.h` | Version der Firmware |
| `REQUIRED_FS_VERSION` | `src/config.h` | Minimale FS-Version, die diese Firmware erwartet |
| `FS_VERSION` | `data/index.html` | Version der installierten Web-Oberfläche (LittleFS) |

### Wann was erhöhen?

| Szenario | `FIRMWARE_VERSION` | `REQUIRED_FS_VERSION` | `FS_VERSION` |
|----------|--------------------|-----------------------|--------------|
| Nur Firmware geändert, kein HTML | ✅ erhöhen | unverändert | unverändert |
| Firmware + HTML müssen **zusammen** geflasht werden | ✅ erhöhen | ✅ auf neuen Wert setzen | ✅ auf gleichen Wert setzen |
| Nur HTML geändert (kein Firmware-Update nötig) | unverändert | unverändert | ✅ erhöhen |

### Release (GitHub Actions)

`.github/workflows/release.yml` läuft **nur bei Push auf `main`** (plus manuell per
*workflow_dispatch*). Feature-Branches werden lokal bzw. in Claude Code gebaut und geflasht.

- Baut `firmware.bin` + `littlefs.bin` (mit `scripts/gzip_fs.py`), prüft
  `FS_VERSION >= REQUIRED_FS_VERSION`
- Release-Tag `fw-<FIRMWARE_VERSION>_fs-<FS_VERSION>`, Assets
  `cineup-io_fw_<FW>.bin`, `cineup-io_fs_<FS>.bin`, `SHA256SUMS.txt`
- Gibt es den Tag schon (Versionen nicht erhöht), wird **nichts veröffentlicht**; die
  Dateien liegen dann nur 30 Tage als Workflow-Artefakt vor
- → Neue Version ausliefern = Version(en) erhöhen und nach `main` mergen

### Mismatch-Warnung

Die Web-Oberfläche zeigt im **System Info**-Block:
- `Firmware: vX.Y.Z` — aus `/api/status` → `version`
- `Web-Interface: vX.Y.Z` — aus der laufenden `FS_VERSION` in `index.html`

Wenn `FS_VERSION ≠ requiredFsVersion` (geliefert von der Firmware), erscheint ein
**amber ⚠-Hinweis** mit Tooltip: *"FS-Version stimmt nicht mit Firmware überein — bitte Filesystem neu flashen (`pio run -t uploadfs`)"*

### Versionsformat

Semantisches Versioning `MAJOR.MINOR.PATCH`:
- `PATCH`: Bugfix (kein API-/Protokoll-Bruch)
- `MINOR`: Neue Funktion, rückwärtskompatibel
- `MAJOR`: Breaking change (Protokoll, Config-Format, Hardware)

## Planned: 16MB Flash / PSRAM

Postponed until all modules can be flashed via USB on site (decided 2026-10-04).

- **Flash**: switch to `board_build.partitions = default_16MB.csv` and
  `board_upload.flash_size = 16MB` (2× 6.4MB app, 3.4MB LittleFS).
  - The partition table can **not** be changed via OTA → USB flash per module.
  - LittleFS moves to another offset → `config.json` is lost (hostname, labels,
    mappings, Modbus/WiFi settings). Back up `GET /api/config` per module first and
    re-enter afterwards. The Ethernet MAC comes from eFuse and does not change, so
    DHCP reservations stay valid.
  - Low urgency: firmware uses ~1.3MB of 3.3MB per app slot.
- **PSRAM (optional, separate step)**: `board_build.arduino.memory_type = qio_opi` +
  `-DBOARD_HAS_PSRAM`; test on one module first. Octal PSRAM uses GPIO 33-37 (no
  conflict with current pin map).

## Maintenance Log

| Date | Change |
|------|--------|
| 2026-02-01 | Initial CLAUDE.md created |
| 2026-02-01 | Updated with full project analysis |
| 2026-02-01 | TCP protocol: `ON:1` → `r1_on`, lowercase, underscore-separated |
| 2026-02-01 | Renamed `impuls` → `pulse` for English consistency; added `README_EN.md` |
| 2026-02-03 | **Major rewrite**: Fixed GPIO pins, added TCA9554 I2C relay driver, added WiFi AP/STA support, corrected Ethernet W5500 SPI pins |
| 2026-02-03 | Added NTP time synchronization (configurable server/timezone) and command log (50 entries) |
| 2026-02-03 | Added RGB LED status indicator: network status (green/cyan/blue/red), command flash (orange), relay activity (yellow), OTA (purple pulsing) |
| 2026-02-14 | Added dual-version system (`FIRMWARE_VERSION` + `FS_VERSION`); GUI shows both with amber mismatch warning; version management workflow documented |
| 2026-02-14 | Added Magenta LED flash for outgoing Input-TCP commands; LED legend in GUI updated; Modbus TCP command reference card added to GUI |
| 2026-09-14 | Hostname now applied to WiFi STA/AP (`WiFi.setHostname()` / `WiFi.softAPsetHostname()`); added mDNS (`<hostname>.local`) with http + cinerelais services |
| 2026-09-14 | Hostname sanitizing (`sanitizeHostname()`): DHCP/mDNS/AP-SSID-safe names (RFC 952/1123), applied on config POST and on load; empty/invalid falls back to `DEFAULT_HOSTNAME` instead of an empty AP SSID |
| 2026-09-14 | UI polish: header status badges stay on one line on mobile (no stretched WS badge), softened the status-dot glow, and split the Netzwerk block out of System Info into its own card (settings cards no longer stretch to the tallest in the row) |
| 2026-10-04 | Fixed `AsyncClient` leak in TCP command server (accepted clients never deleted → heap exhaustion, module only answered ping), double delete in Input-TCP `onError`/`onDisconnect`, keepalive for half-open clients; added health check task with auto-reboot, `resetReason`/`healthReboot`/`minFreeHeap`/`maxAllocHeap` in `/api/status`, memory + last restart in GUI (FW 1.1.6, FS 1.2.5) |
| 2026-10-04 | Corrected build config docs (8MB layout, no PSRAM; board has N16R8); documented postponed 16MB/PSRAM migration |
| 2026-10-05 | Backup export: file name `<hostname>_backup_<YYYY-MM-DD>.json`, `tcpDevices`/passwords no longer exported; import no longer wipes WiFi passwords with the empty values from the backup; System Info "Speicher" compacted to `frei / min / Block KB` (FS 1.2.6) |
| 2026-12-05 | Field analysis (3 modules, same FW/config): Saal 1 `loop` health reboots, Saal 2 slow page load = bulk transfer 16 KB/s vs. 330 KB/s (network/cable, not firmware). Fixed wrap-around false positive in loop stall check; added loop stage breadcrumb, `loopMaxGap`, `healthRebootCount`, Ethernet link speed/duplex/autoneg/link drops; gzipped web interface via `scripts/gzip_fs.py` (FW 1.1.7, FS 1.2.7) |
| 2026-12-05 | Added GitHub Actions release workflow (main only): builds firmware + LittleFS, publishes a release per new FW/FS version combination |
| 2026-12-21 | Renamed product to cineup IO 8 (extensions: cineup X8 / X6); default hostname/AP SSID `cineup-io`, mDNS service type `_cineup-io._tcp` (was `_cinerelais._tcp`), repo renamed to `cineup-io`, release assets `cineup-io_*`; release notes now warn that flashing LittleFS erases `config.json` (FW 1.1.8, FS 1.2.8) |
