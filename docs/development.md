# Development

How the code is laid out, how to test a change, and the rules that keep existing installs working.

## Tests

The tests replace Home Assistant with small stand-ins, so they need only Python 3.13 and `pytest`. From the repository folder:

```bash
python -m pytest -q
```

```bash
ruff check custom_components tests
```

Some tests check these pages too: links, services, example entity IDs and the S07 API paths.

GitHub runs both on every pull request, along with the HACS and Home Assistant validators.

Because Home Assistant is replaced, the tests can't show that a setup screen opens or an entity loads. Try those in a real Home Assistant. What needs a real car is in [TESTING.md](../TESTING.md).

## How data moves

1. `coordinator.py` polls the car every minute, using the protocol the car reports: REST for the S07, MQTT for the S05, SDA over REST for the E07.
2. `api.py` turns each answer into one shape, whatever the protocol. It is the shape of the S07's REST answer, described in [S07 REST API](s07-api.md#what-the-state-means).
3. On the S07, live MQTT pushes are laid over the last poll, and the newer value wins.
4. The entity files read that one shape. They don't need to know which protocol it came from.
5. A command waits its turn in the coordinator, is sent by `api.py`, then checked against the car's own reading.

## Files

All in `custom_components/deepal/`.

| File | What it holds |
| --- | --- |
| `__init__.py` | Setup, upgrades from older versions, and most services |
| `config_flow.py`, `repairs.py` | The setup, options and repair screens |
| `coordinator.py` | Polling, the live connection, the command queue and what happens after errors |
| `api.py` | The cloud client: login, reads, commands, MQTT, and turning each car's data into one shape |
| `probes.py` | The read-only checks in Download diagnostics |
| `mqtt_packets.py`, `errors.py` | MQTT packets, and the client's errors |
| `capabilities.py`, `gating.py` | Which controls a car offers, and creating sensors only once there is data |
| `charge_schedule.py` | The charging schedule, including the S05 hybrid's rules |
| `countries.py`, `const.py` | Countries and clusters, and defaults and intervals |
| `error_codes.py`, `engineering_code.py` | Meanings of the car's error codes, and the engineering menu code |
| `diagnostics.py` | The diagnostics download, and what is hidden in it |
| `entity.py`, `sensor.py`, `binary_sensor.py`, `climate.py`, `lock.py`, `number.py`, `switch.py`, `time.py`, `button.py`, `image.py`, `device_tracker.py`, `update.py` | The entities |
| `parked_address.py` | The Parked address sensor and its OpenStreetMap lookup |
| `cover.py` | Only removes the old window and boot covers |
| `strings.json`, `translations/` | On-screen text |

## Rules

- **Keep entity keys.** The key is part of the unique ID, so changing it makes a new entity and loses the history.
- **Entity names stay in English.** Home Assistant makes new entity IDs from translated names. States, setup screens and errors are translated. A test checks this.
- **Every text goes in `strings.json`, `en.json` and the four translations.** A test checks that none are missing.
- **A new country** needs one line in `countries.py`, its name in [regions.md](regions.md) and its code in `hacs.json`. A test checks they agree.
- **Don't map a signal on its name alone.** Compare it with a known state of a real car first: many fields hold a fixed value that means "no reading".
- **Hide private values.** Anything new that could hold a VIN, plate, token, PIN, account ID or position must be hidden in `diagnostics.py`.
- **Never resend a command** when its answer is lost. The car may already have it.
- **Add a line to [CHANGELOG.md](../CHANGELOG.md)** under Unreleased, saying what changes for the owner.

## Releases

Move the Unreleased notes under the new version and date in the changelog, set the same version in `manifest.json`, merge, then publish a GitHub release tagged `v` plus the version. Betas are marked as pre-releases.
