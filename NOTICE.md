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
