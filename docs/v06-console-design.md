# H910P native console design and qualification

The approved December 16 instrument console is precise, restrained and technical;
the design reference is a rack-mounted enterprise UPS front panel. A full-width
60 px graphite #172832 masthead carries the original white Dell mark; navigation
is white, 248 px wide, with #006e9d active indicators. Workspace #f0f4f7, ink
#172832, muted #4f606d, rule #dce4e9, verified-state green #087344,
warning #80510b, and fault #a12c22 are shared across all pages. System sans,
tabular measurement values, 8 px corners and 180 ms transitions form the
common design. The signature element is a paired load/battery instrument
cluster with a live source/battery/output diagram and the unchanged existing
rack illustration. At 850 px navigation becomes a keyboard-operable drawer.

The native interface has 16 destinations: all 15 preexisting native pages
remain, with a dedicated output-groups page added. Overview reads authentic
API values and retained verified history, not fabricated sample data; no
24-hour history or watts are inferred. The host simulator remains explicitly
identified. Native access control is a link to the actual capability status,
not a fake lock button. Forms, tables, controls, warnings, empty states,
draft editors and update pages use the same visual system.

Validation: 23 DOM/API tests, 78 native Python tests, native C tests and JS
syntax check passed in the audit environment. Real browser test is supplied
as v06/tests/test_console_browser.py but cannot run in the audit environment:
the installed Chromium executable is absent. Run it using a working Chromium
and Playwright after make -C v06 all. The exact hardware is not connected to
this environment.

IMPORTANT: The native weak H910P board port still halts before physical
hardware initialization. Native target does not serve the static web assets,
and native settings, sessions, power operations and update installs are not
physically qualified. This source change is not a stable or flashable release.
The Dell-derived compatibility branch remains separate and must pass exact
OEM-archive packaging and actual card tests before publication as stable.
