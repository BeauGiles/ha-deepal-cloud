"""Keep the send_test_mqtt_command schema and services.yaml in step.

beta30 added `skip_pin` to the handler and services.yaml but not to the
voluptuous schema registered with the service, so Home Assistant rejected it
with "not a valid option at 'skip_pin'". voluptuous is stubbed in the test
suite, so the schema can't be exercised directly; instead this checks, at the
source level, that every field documented in services.yaml is also a key in the
registered schema (which is what the bug violated).
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "custom_components" / "deepal"
SERVICE = "send_test_mqtt_command"


def _schema_block() -> str:
    src = (ROOT / "__init__.py").read_text()
    match = re.search(r"_SEND_TEST_MQTT_COMMAND_SCHEMA = vol\.Schema\(\s*\{(.*?)\}\s*\)", src, re.S)
    assert match, "could not find _SEND_TEST_MQTT_COMMAND_SCHEMA in __init__.py"
    return match.group(1)


def _service_fields() -> list[str]:
    src = (ROOT / "services.yaml").read_text()
    block = re.search(rf"\n{SERVICE}:(.*?)(?=\n\S|\Z)", src, re.S)
    assert block, f"{SERVICE} not found in services.yaml"
    fields = re.search(r"\n  fields:(.*)", block.group(1), re.S)
    assert fields, f"{SERVICE} has no fields block"
    return re.findall(r"\n    (\w+):", fields.group(1))


def test_every_service_field_is_a_schema_key():
    block = _schema_block()
    missing = [f for f in _service_fields() if f'"{f}"' not in block]
    assert not missing, f"fields in services.yaml but not in the schema: {missing}"


def test_skip_pin_is_in_both():
    assert "skip_pin" in _service_fields()
    assert '"skip_pin"' in _schema_block()
