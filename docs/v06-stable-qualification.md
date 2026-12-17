# Independent native firmware research qualification ledger — H910P
Research ledger, updated 2026-12-17. This is not the release gate for the Dell-derived 0.6.0 management console. Target: a self-contained, independent UPS network management
card, not a Dell XML wrapper, not a host service, and not a renamed v0.5 image.

## Current engineering baseline

- Stable rollback reference: main, v0.5.10 (Dell-derived).
- Embedded management console: fix/access-control-session, v0.6.0 (stable publication pending).
- Independent application: dev, historical 0.6.0-alpha.1 research-only; not the console release.
- Approved branding/assets and all 15 original management destinations are
  product requirements. The compatibility design remains the visual reference.
  Native host preview now includes the exact existing Dell logo and rackmount
  illustration, not a claim that the approved design is fully ported.

## Qualification matrix

| Area | Verified implementation | Remaining stable acceptance |
|---|---|---|
| Boot, recovery, flash | ARM7 big-endian linker and structural NET+OS image checks | Real installed bootloader, flash/RAM geometry, protected sectors, recoverable native start, cold/repeat boot, recovery |
| Ethernet and network | MAC/DMA, PHY, bounded TCP/IPv4, VLAN and emulator tests | Qualified physical BSP, DHCP/static IPv4, DNS, IPv6, VLAN, live network configuration/rollback |
| UPS telemetry | SHUT/HID parser, report freshness and replay guard, typed measurements, event/history model | Physical UART wiring, baud, source identity, descriptor and calibrated measurements on H910P; no invented readings |
| Power operations | Policy and advisory models | Physical control protocol, explicit on/off/restart and delays for all supported outputs, hardware test with protected loads disconnected |
| Schedule/shutdown | Seven-day schedule, shutdown policy, agent coordinator and storage codec | Real current time, authenticated save, execution, warning/acknowledgement, power-cycle persistence |
| Access & security | Native session engine, fail-closed access capabilities | TLS, entropy, password KDF, credential provisioning/change, revocation, CSRF and permission enforcement on card |
| Management configuration | 302-field schema and limited typed network/system model, journal simulation | All 294 RW/WO values supported or explicitly model-inapplicable, verified save and readback, native network recovery, certificates and reset |
| Notifications | Native event router, bounded delivery queue, policy journal, existing 20%/25% battery hysteresis | SMTP with four email slots; independent Monita/Discord/ntfy routes with no artificial four-slot cap, actual TLS/HTTP delivery, test, retries, durable recovery, no mandatory external relay |
| Monitoring/logs | Typed events, bounded stored history, export UI, event journal codec | Actual measurement, event/system retention and clearing, persistence, restart and export tests |
| SNMP and time | SNMPv2c codec, NTP response validation | Real UDP services, SNMPv1/v3 policy and authPriv, trust, NTP, RTC, timezone/DST |
| UI | All 15 routes in loopback-only native preview and simulated/unknown states | Approved redesign matched end-to-end, on-card assets served, all management actions work, desktop/mobile/keyboard browser tests on exact released image |
| Updates | GitHub discovery, manifest/SHA-256 checks, structural research image | Signed manifests, qualified trust keys, actual on-card install, recovery/rollback, release-channel workflow; no automatic promotion |
| Stable publication | Existing release integrity tooling and native research CI | Exact binary hash/commit, hardware qualification record, no critical regression, tested recovery, explicit promotion to main |

## Current audit corrections (dev)

- Telemetry expiry now records a single offline transition even when the
  monitoring client is absent; the target runtime and service operations advance
  expiry. Restored telemetry records its new online transition.
- Low-battery trigger is 20%, recovery 25%; absence of a battery cannot be
  presented as a low-charge or recovered battery. Unknown telemetry remains
  unknown.
- Native management preview reports telemetry errors even while the API is
  reachable, and avoids converting missing numeric data into 0 V or 0 minutes.
- Native preview includes the original Dell logo and approved UPS illustration
  through a fixed asset allowlist and preserves all existing native workflows.
- Host and simulated API tests validate these changes. Physical card testing,
  actual ARM link on the changed commit and published stable artifacts remain
  pending until independently verified.

## Hardware stop condition

The actual target reset continuation still calls the weak
`ou_h910p_port_prepare()`, which deliberately returns -1. The native firmware
halts before starting the board runtime without a qualified hardware adapter.
The on-card HTTP service is currently API-only; static HTML/CSS/JS is served by
the loopback host preview, not by the native card target. No stable status can
be assigned by changing a version string or packaging this research ELF as BIN.

The live Dell-derived compatibility UI's rejected hostname write is a separate
confirmed incident. The factory static resource inspection returned no
forms for /set_net.htm, /ups_cont.htm or /set_sys.htm (27, 26 and 18 dynamic
items respectively). Real rendered controller markup or a trace of an
operator-approved write is required; do not infer the missing CGI fields.

## Release evidence

The pre-audit dev commit e0ac1c94655287c1fe0c024137c40770d20ea38b passed
GitHub Actions run 43482352714 (host tests, ARM7 cross-link, resource gates,
ASan/UBSan). In the audit environment, make all test passed 58 C executable
checks and 78 Python tests; 22 JS DOM/API simulation tests passed after the
UI corrections. The host HTTP tests cover both exact new asset routes.
No live hardware, serial probing, firmware upload, or UPS control was executed.

Stable acceptance requires the gates in ADR-0002 and the native test-gates
document. Maintain the old release until the complete new firmware is proven.
