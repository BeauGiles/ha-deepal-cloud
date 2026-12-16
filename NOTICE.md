# Third-party notices

## Sunek0/ha-deepal-alternative (MIT)

Parts of this integration reuse ideas, request shapes, signal names and value
conventions from <https://github.com/Sunek0/ha-deepal-alternative>, which is
licensed under the MIT licence: the Deepal E07 (SDA) condition request and signal
mapping, the S05 MQTT payload key names, the ASEAN CA gateway host, and the
approach to diagnostics, the vehicle wake, the image fallback, the `H:MM`
charge-time format and the read-only, listen-only approach to the TLV (S07) MQTT
session. The code here was
written for this integration.

```
MIT License

Copyright (c) 2026 Deepal Alternative contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Other upstream projects (no published licence)

This integration is built on [danperks/ha-deepal](https://github.com/danperks/ha-deepal),
and includes work from [kobizz/ha-deepal](https://github.com/kobizz/ha-deepal)
and [DylanTusler/ha-deepal](https://github.com/DylanTusler/ha-deepal). Those
repositories do not publish a licence, so the parts of this repository that come
from them remain the copyright of their authors and are **not** covered by the
MIT licence in [LICENSE](LICENSE). Their authors are credited in the README, the
CHANGELOG and the commit history.

## What the MIT licence in LICENSE covers

[LICENSE](LICENSE) applies to Beau Giles's own work: the original
[BeauGiles/ha-deepal](https://github.com/BeauGiles/ha-deepal) (MIT), which this is
the second version of, and the changes made in this repository. It does not
relicense code from the projects above.

## Project history

This is the **second version** of my original Deepal integration, [BeauGiles/ha-deepal](https://github.com/BeauGiles/ha-deepal) (now archived). Version 1 was read-only: you captured the app's tokens yourself with a proxy tool and pasted them in. It already had the vehicle image, the VIN as the device serial number and the OTA firmware status.

For version 2 I wanted account login and remote control instead of hand-captured tokens, and [danperks/ha-deepal](https://github.com/danperks/ha-deepal) had already built both, plus Deepal S05 support. So rather than redo that work, I rebuilt this version on top of it (by way of [DylanTusler's fork](https://github.com/DylanTusler/ha-deepal), which added Australia). That's why GitHub shows this repository as a fork of danperks/ha-deepal. Everyone whose work is included is listed under [Credits](README.md#credits) and above.

On top of that base, this version:

- Fixes incorrect logic for charge-gun connection status, the "Charging" binary sensor, and "Charging schedule enabled" (all three were reading the wrong values)
- Brings back features from version 1 that the upstream fork didn't have: the vehicle image entity, VIN as the device serial number, and the OTA firmware status sensor
- Renames entities to AU/UK conventions throughout (Odometer, Tyre, Boot) with keys aligned to the real Deepal API fields
- Adds icons and consistent sentence-case naming across every entity, matching current Home Assistant style guidance
- Disables a couple of noisy diagnostic-only entities by default

Full details are in [CHANGELOG.md](CHANGELOG.md).

> [!NOTE]
> Because entity keys changed from the upstream fork, upgrading will create new entities rather than renaming existing ones in place, so you'll want to re-add any dashboard cards or automations that reference the old entity IDs, and remove the old (orphaned) entities from the entity registry.
