"""The documents must match the code: links, services, entity IDs and API paths."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "custom_components" / "deepal"
PAGES = [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]


def _anchors(page: Path) -> set[str]:
    text = re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.S)
    headings = re.findall(r"^#+ (.*)$", text, flags=re.M)
    return {re.sub(r"[^\w\- ]", "", re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", h).lower()).replace(" ", "-") for h in headings}


def test_links_between_pages_work():
    broken = []
    for page in PAGES:
        for link in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
            if link.startswith("http"):
                continue
            name, _, anchor = link.partition("#")
            target = (page.parent / name).resolve() if name else page
            if not target.exists() or (anchor and anchor not in _anchors(target)):
                broken.append(f"{page.name}: {link}")
    assert not broken


def test_every_service_is_documented():
    services = re.findall(r"^(\w+):", (CODE / "services.yaml").read_text(encoding="utf-8"), flags=re.M)
    page = (ROOT / "docs" / "entities.md").read_text(encoding="utf-8")
    assert services
    assert [name for name in services if f"| `deepal.{name}` |" not in page] == []


def test_the_examples_use_the_ids_a_new_install_gets():
    names = json.loads((CODE / "strings.json").read_text(encoding="utf-8"))["entity"]
    ids = {
        f"{domain}.<car>_{re.sub(r'[^a-z0-9]+', '_', entity['name'].lower()).strip('_')}"
        for domain, entities in names.items()
        for entity in entities.values()
    }
    used = set()
    for name in ("example-automations.md", "live-activities.md"):
        for block in re.findall(r"```yaml.*?```", (ROOT / "docs" / name).read_text(encoding="utf-8"), flags=re.S):
            used |= set(re.findall(r"\b\w+\.<car>_\w+", block))
    assert used
    assert used - ids == set()


def test_the_api_page_matches_the_requests_in_the_code():
    code = "".join((CODE / name).read_text(encoding="utf-8") for name in ("api.py", "probes.py"))
    page = (ROOT / "docs" / "s07-api.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"`(intl-app-[\w./-]+/[\w./-]+)`", page))
    documented |= {f"intl-app-car-control/api/{path}" for path in re.findall(r"^\| [^|]+ \| `((?:control|charge)/[\w/-]+)` \|", page, flags=re.M)}
    assert len(documented) > 20
    assert {path for path in documented if f"/{path}" not in code} == set()
    commands = set(re.findall(r'/intl-app-car-control/api/((?:control|charge)/[\w/-]+)"', code)) - {"charge/plans"}
    assert {path for path in commands if path not in page} == set()


def test_a_choose_default_sits_inside_its_choose():
    """At the list's own indent, ``default:`` makes the whole automation invalid YAML."""
    for page in PAGES:
        for block in re.findall(r"```yaml.*?```", page.read_text(encoding="utf-8"), flags=re.S):
            for indent in re.findall(r"^( *)default:$", block, flags=re.M):
                assert re.search(rf"^{indent[:-2]}- choose:$", block, flags=re.M), page.name
