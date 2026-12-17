# Changelog

## 0.6.0 — Managed UPS console

- Verify manager credential updates by authenticating with the proposed login, including when the XML service replies HTTP 400. Never repeat a write or label an unaccepted credential as changed. Card-specific write and restart behavior remain subject to hardware qualification.

- Remove legacy page handoffs from all 15 console routes. FLASH status is read and displayed in the console; it does not prove the installed image identity. Credential-write acceptance and management-card restart still require hardware verification.

- Access control: display the authenticated manager account, reject unchanged usernames before submitting, explain the OEM ten-character limit and confirm new passwords without revealing them. HTTP 400 on the current manager write remains a live-device investigation; added a read-only access form inventory tool.

- Current product version is 0.6.0, without a prerelease suffix. The independent C firmware remains a separate research track.
- Consolidates the redesigned 15-page management console, readiness and sign-in, authenticated telemetry, corrected UPS artwork, configuration readback, firmware discovery, lossless packaging and read-only live resource verification from the preceding development builds.
- Stable publication requires successful qualification of the exact built image on the physical H910P card. This entry does not assert that hardware acceptance has occurred.

## 0.5.11-beta.6 — Console consistency and release discovery candidate

- Align management settings, notification tables, operational summaries and recent event severity presentation with the approved enterprise console.
- Discover installable stable/beta releases by tag and compatible BIN assets, independent of whether GitHub stores a branch or commit SHA as the release target.
- Show research releases as unavailable for installation; never offer a research artifact as a BIN.
- Add release discovery regression tests to the offline Docker firmware build.
- Exact factory-image packaging and physical card regression remain pending.

## 0.5.11-beta.5 — Configuration incident candidate (not hardware-qualified)

- Configuration incident follow-up: preserve failed edit dialogs and requested values, report exact HTTP status without guessing why the card rejected a request, and verify non-secret HTTP 400 writes using a read-only query without repeating the write. Credential submission ends the cached session; unreadable or delayed readback is not displayed as success. Reset feedback and scroll on navigation. Factory form inventory tool collects names and CGI paths without device values. Live configuration acceptance remains unresolved.

## 0.5.11-beta.4 — Dell enterprise console redesign (experimental)

- Approved compact charcoal masthead with the original Dell logo, light sidebar and unified live UPS instruments. All 15 routes, OEM commands, configuration fields, authentication/session fixes and notification integrations remain intact.
- Overview includes load and battery gauges, power path, runtime, delivered power, frequency, recent events and outlet states. Historical chart uses only the existing bounded live samples; the rackmount image is an illustration, not hardware identification. No per-outlet power values are invented.
- Responsive layouts, direct keyboard navigation, existing confirmation flows and unavailable/error states retained. Source and browser regression tests included; physical firmware qualification remains required.

- Packing correction: preserve the full gzip UI with a reversible 122-symbol ASCII encoding, reducing the reported 36,972-byte compressed payload from 46,215 to 42,772 encoded bytes. Build now validates exact final BIN asset recovery and executes the exported loader in Node before publishing a distribution image. Factory-size compliance and RomPager delivery of the extended ASCII alphabet must still be qualified on the real archive/card.

## Unreleased — Access control, session and device-configuration fixes

Verified against the card's real configuration schema (`docs/v06-oem-capability-inventory.json`); not yet verified on hardware.

- **Static IP / DHCP:** `System.Network.IPAddress` and `HostName` are write-only on the card and were filtered out of the UI, so the address could not be set. Write-only fields are now editable, and the Network page has a Static IP / DHCP dialog that validates address, mask and gateway together and writes mask, gateway, address, then DHCP last.
- **HTTP 400s:** UPS control Restart sent `0` to a field whose minimum is 10; it now sends 10. Schedule times (`-1` = off, 30-minute steps), temperature unit `F`, report hour and other `Time`/`List`/`Float` fields were validated with the wrong grammar and are now parsed from the card's type strings (ranges, `/step`, `:$variable`). Schedule and report hours use time-of-day selects. The card's 400 is reported as such.
- **False failures:** restart-required and write-only fields no longer report "not confirmed" when they cannot be read back yet.
- **Pages:** settings are routed by the card's real group ids, so Time (sync, daylight), SNMP/NMS, Access, Schedule and Environment fields appear where expected. The passphrase field is now masked.
- **Sign-in:** a deliberately wrong login must be refused by a resource before the real login is accepted; the card refusing to enforce authentication is reported instead of silently accepted. Changing the manager login/password or any mid-session 401 returns to sign-in instead of a dead session. Username kept after a rejected sign-in. Lock also clears settings, power groups, dialogs and the relay token.
- Every management page offers an Open original Dell page link.
- Build: the embedded JavaScript is minified with terser (`npm ci`, pinned in `package.json`) so the payload fits the factory image-size limit. Without terser the builder warns and embeds unminified code.

## 0.5.10 — Tab session continuity and XML transport reliability (experimental)

- Restored authentication across a same-tab refresh by saving the NMC Basic header in tab-scoped browser storage and revalidating it before showing controls.
- Lock now clears tab storage and in-memory authorization; rejected cached credentials are discarded.
- Serialized all device XML and CGI operations to prevent poll/configuration races on the memory-constrained NMC.
- Added a single bounded retry for idempotent XML reads, retained last valid measurements on one missed poll, and preserved visible warnings for repeated failures.
- Retained all prior management pages, four native email slots, unlimited relay destinations and separate SMTP configuration.
- Switched the embedded Dell logo to the equivalent encoded SVG data URI and trimmed unused runtime code to remain within the factory firmware image limit.
- Added session restoration and XML regression checks; on-device validation remains outstanding.


## 0.5.9 — Browser sign-in correction (experimental)

- Changed the formal browser sign-in request and card API requests to use explicit Basic Authorization without browser-managed Basic-auth credential negotiation.
- Corrected the error displayed when the device sign-in request times out.
- Preserved card-side authorization and in-memory credentials; no authentication bypass.
- Removed developer-facing notification disclaimer from the management screen.
- Retained and retested the four native email slots, provider-specific destinations, and separate SMTP manager.
- Added dedicated authentication regression checks and rebuilt the firmware under the factory image-size limit.

## 0.5.8 — Notification manager

- Unified notification destinations in a table, with up to four native email recipients and unlimited additional supported relay destinations.
- Added separate SMTP configuration modal and destination-level actions.

## 0.5.11-beta.1 — Release channel selection (dev)

- Added a Release (main) / Beta (dev) selector to the Firmware page.
- Beta discovery now filters for published prereleases targeting `dev` and requires an H910P BIN asset before offering a download.
- Preserved manual FLASH-write confirmation and the stable v0.5.10 baseline on `main`.
- Expanded browser tests for channel switching and correct beta asset selection.
