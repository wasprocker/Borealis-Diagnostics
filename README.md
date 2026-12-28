# Pontus Diagnostics

Experimental, stand-alone read-only Sensus tile for IHU 3.0. No dongle, phone, laptop, cloud login or background service. **Vehicle diagnostics remain unverified.** This project is independent of Volvo and V-Tool. Unofficial software can damage a head unit. Bench testing is recommended before vehicle use.

## Find the test build in SPAppstore

For an existing, working [SPAppstore (Homebrew)](https://github.com/aaayd/SPAppstore) installation on Volvo Sensus IHU 3.0.

1. Open **Repositories → Discover** and search for **Pontus Diagnostics**. Choose the repository by **wasprocker** and tap **Add**. Use **All** if the repository is already in your list.
2. If search has not indexed the repository yet, use **Repositories → Add repository** and enter `wasprocker/Pontus-Diagnostics`.
3. Open **Apps** and look for **Pontus Diagnostics**. Verify the owner and package ID `0x000000B7`. Cancel if the ID belongs to an unrelated app.

This repository is public and listed for discovery. The package contains no firmware or Homebrew update. The [Homebrew author](https://github.com/aaayd/SPAppstore) warns about restart loops on IHU 3.0/3.1 with old releases (1.1.3 and earlier).

Only use while parked. Opening the tile reads local uptime and HDD3 free space. **Scan car** asks for parking confirmation before a single pass, limited to 30 seconds. Stop cancels the connection. Scanning stops when hidden. There is no motion interlock. Stop if a warning appears. Results are snapshots, kept in memory until a new scan or process exit. Do not rely on this tool for safety or repair decisions.

## What to expect

Version 0.3.6 adds a [choice of tests](preview/choices.png) under **Scan car**. Use **Quick check** for a single photo of [all connection results](preview/quick.png) on **System**. Both scan modes replace the previous scan. No adapter is required to run the checks.

- **Quick check** opens TCP once and observes it for up to about 150 ms. On a clean close or an open connection at the end of the observation, the app closes its socket and checks up to two UDP status messages. It sends no TCP payload, requests no routing and never reads a module. Open at check only means no close was seen at that point.
- **Full scan** uses the normal read-only scan. If TCP closes with no reply before or just after activation, the app checks up to two UDP status messages and opens System automatically.
- **System → Self-test** reruns six offline checks for request encoding, routing responses, fault records, data records, UDP responses and display conversions. They also run at startup and on each scan. The tests use isolated sample bytes and never populate vehicle readings. A pass refers only to the software. Running the offline test refreshes local uptime and disk space while preserving the previous vehicle results.

| Check | What the result means |
|---|---|
| TCP connection | Opened means the socket connected. The endpoint's diagnostic role is unverified. |
| TCP routing or hold | [Closed before send](preview/before-send.png) means zero TCP request bytes. [Closed after send](preview/routing.png) describes when closure was observed. Neither reveals the cause. Checks begin as soon as the connection is detected. Full scan waits at least 150 ms before sending. |
| UDP power mode | A standard diagnostic power mode query. Ready describes the reported diagnostic state only. It does not indicate engine state or grant access. |
| UDP capacity | A standard entity status query. A valid reply identifies a gateway or node and its reported active and maximum connections. No reply is inconclusive. |

Both optional status reads use [DoIP](https://www.autosar.org/fileadmin/standards/R24-11/CP/AUTOSAR_CP_SWS_DiagnosticOverIP.pdf) sections 7.3.2.5.1 to 7.3.2.5.4. One datagram per question goes to the same fixed address and port, with up to 1.5 seconds per reply. A timeout on the first question still allows the second. An explicit rejection, malformed reply, socket error or cancellation stops the sequence. No UDP reply triggers a TCP retry or a module request. Other TCP outcomes skip the UDP questions. Times include roughly 50 ms polling intervals.

As in 0.3.3, the app uses the 11-byte routing activation payload with an all-zero optional field, following the first request in [OpenIHU Diagnostics](https://github.com/aaayd/OpenIHU-Diagnostics/blob/main/core/link/doip.c). At most one TCP routing activation request is attempted per scan.

The [System screen](preview/routing.png) shows the request bytes accepted by the local socket (TX, including the 8-byte header), bytes received during routing (RX), and elapsed milliseconds. TX does not confirm delivery. Zero RX means the app read no reply bytes. A closed connection alone gives no reason for closure. A negative reply stops the scan. Counters stay in memory and reset on the next scan.

- The app makes one normal TCP connection to the proposed built-in DoIP endpoint. Direct diagnostics from the IHU to the VCM have **not** been established. A refused, blocked or timed-out connection is a useful test outcome. Record the displayed phase and numeric error. No alternate routes, firewall changes, discovery scans, or authentication attempts.
- If routing is accepted, the app requests DTCs from engine, transmission, central electronics, driver display, climate and brake modules. It shows raw three-byte UDS identifiers and [status flags](https://uds.readthedocs.io/en/latest/pages/knowledge_base/dtc.html). Records that only say a test has not completed (0x10, 0x40 or 0x50) are counted separately. Incomplete tests do not establish that a module is healthy.
- **Faults** shows up to 32 codes per module, with the full count retained. Warning requests and failed tests come first within each module, ahead of history. An older code may still be listed after the latest test passed. The app does not infer a manufacturer-specific diagnosis or severity.
- The status bar identifies connection, gateway routing or the specific query where a scan stopped. Returning from a hidden view marks previous results. Cancelling the parking prompt preserves them. Confirming a new scan clears them even if the new connection fails.
- Eight single readings cover starter and auxiliary voltage, battery charge and current, transmission oil temperature, boost air temperature, cabin temperature and distance since service. Support varies. Conversion rules are experimental.
- The parser expects the [2017 V90 record lengths](https://github.com/OBDb/Volvo-V90/tree/174ea6983c4516e1241c420e20b6cf45436427db/tests/test_cases/2017/commands). Cabin temperature uses the first byte of a two-byte record (9843). Distance since service uses the first two bytes of a six-byte record (D903). The app stops on a length mismatch, so a different software variant may produce partial results.
- Unread means unknown. A zero applies only to a successful response for that module. A negative response is marked NRC. No fault clearing, configuration, programming, routines, security access, VIN requests, report uploads or stored vehicle logs.
- Remove via Homebrew's Installed tab. The app does not register a startup service.

## Development

Python 3.12, Git, Node and a C++ compiler. Run `python -m pip install ziglang==0.17.1 Pillow`, then `python build.py`. The builder checks out the pinned [SPAppstore](https://github.com/aaayd/SPAppstore/tree/a5ff9c18846f41927f01d5d5110e9dc9ea142e59) toolchain, adapts the shell, cross-compiles for Cortex-A9, runs the upstream PE checks and checks the Homebrew index in `build/repository`. The repository ZIP is for Homebrew, not for direct USB flashing.

## Simulator

Install Python 3.12 with `python -m pip install ziglang==0.17.1 Pillow unicorn==2.1.4 PyQt5==5.15.11`. Run from a fresh checkout with Git and a C++ compiler. The first build fetches the pinned upstream code.

```sh
c++ test.cpp -o test && ./test
node test-data.js
python build.py
python simulate.py
python screen.py
```

[ARM results](preview/simulation.json) | [Modules](preview/modules.png) | [Faults](preview/faults.png) | [Readings](preview/readings.png) | [Partial results](preview/partial.png) | [Compact view](preview/compact.png)

[Prioritized codes](preview/priority.png) | [Incomplete tests](preview/untested.png) | [Connection refused](preview/refused.png)

Tests cover cancellation, connection and protocol errors, repeated pending replies, fragmented I/O, missing readings, incomplete tests, several dozen records per module and recovery after a failed scan. The 30-second limit uses a simulated clock. Amber flags codes, incomplete results or unavailable diagnostics. A completed scan does not imply a healthy vehicle.

Each screenshot uses simulated data. The simulator executes the packaged ARM binary with SPAppstore's Unicorn framework. Windows CE, Qt calls, the HMI and the diagnostic gateway are simulated. No live sockets, firmware or user data are needed. The 3.0 profile uses Cortex-A9. The 3.2 profile uses Cortex-A15 as an additional compatibility check only. The package targets 3.0.

The desktop test replays the ARM program's property changes into the real QML in Qt 5.15. This checks layout and touch controls separately from the native code. It does not show that Qt 5.1 will load the app in a particular car or that a real gateway will accept diagnostics.

The [OpenIHU QEMU instructions](https://github.com/x119/OpenIHU/blob/main/sdk/docs/emulator.md) require a separate kit and private firmware. The guide says QtArbiter does not start in that setup. These ARM and desktop tests are a separate simulation, not a boot of Volvo firmware. Never upload firmware into this public repository.

## Evidence and notices

Signal definitions and [2017 recordings](https://github.com/OBDb/Volvo-V90/blob/HEAD/tests/test_cases/2017/command_support.yaml) from [OBDb](https://github.com/OBDb/Volvo-V90/blob/HEAD/signalsets/v3/default.json). These support the choice of identifiers, not the availability of the head-unit path. Module addresses and gateway assumptions follow [OpenIHU Diagnostics research](https://github.com/aaayd/OpenIHU-Diagnostics/blob/main/docs/sources.md). The older-unit test here is separate from that project's 3.2 application.

Required Notice: Copyright (c) 2026 aaayd (https://github.com/aaayd)

The adapted startup and shell are based on SPAppstore. Noncommercial use under [PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/). The distributed package includes the upstream licence and the MIT notice for the [OpenIHU runtime](https://github.com/x119/OpenIHU).
