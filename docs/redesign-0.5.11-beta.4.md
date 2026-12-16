# Dell H910P enterprise console — v0.5.11-beta.4

This is the approved December 16 design implemented on the access-control/session patch branch. It does not replace the original Dell device handlers or the independent native v0.6 firmware.

## Design contract

Precise, polished, and technically sophisticated. The local UI uses a charcoal `#17252F` masthead, original Dell white logo, a white navigation rail, light `#F3F6F8` canvas, Dell blue `#0076AA`, ink `#1C2B36`, and semantic green/amber/red states. Typography uses the installed Segoe UI / Arial / Helvetica stack, tabular metrics, and a compact 60 px masthead. Layout uses a 248 px navigation rail and a unified overview instrument panel, with responsive stacking and mobile navigation. The 9 px panel radius and 180 ms control transitions are restrained; reduced motion remains supported.

The original `dell-white.svg`, `dell-white.png`, and inline icon paths are unchanged. The new 320 px wide WebP is an illustrative crop of the approved design, not a hardware identification photograph. Its bytes are included in the existing embedded asset bundle without any external requests.

All 15 management routes and the existing configuration, controls, power safeguards, SMTP and notification bridge, authentication, firmware discovery and OEM fallback contracts remain unchanged. The overview only uses existing native observations. History is limited to the retained session samples (up to 72), not a fabricated 24-hour archive. Per-segment wattage or description is not fabricated: the output table uses reported group names and switching states, and displays UNREPORTED or UNKNOWN when applicable.

## Validation

From the repository root:

```sh
node test_redesign_contract.js
node test_schema_contract.js
node test_session_restore.js
python3 -m unittest test_auth_credentials.py -v
python3 test_redesign_browser.py
```

The last test requires a real Chromium executable and Playwright; set CHROMIUM_PATH if needed. It renders the unbundled source with a mocked card at 1600, 1280, 390 and 360 px widths and checks all routes and locking. The firmware builder continues to pack the original Dell resource slots and enforce the exact 1,517,029-byte factory ceiling. The separate Docker build executes the source contract before packaging.

For a qualified BIN use the existing `deploy/deploy.sh build` workflow with the correct vendor archive and inspect the produced checksum and validation report. Do not assume a new BIN is qualified merely because the source tests pass. Actual firmware packing, browser testing, and physical card operation must pass before promotion or flashing.
