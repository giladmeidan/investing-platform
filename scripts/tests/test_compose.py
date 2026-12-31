"""There is no sign-in, so nothing may listen on another address (ADR-005)."""

import re
from typing import Any

import yaml

import tasks

ROOT = tasks.FOLDER.parent
COMPOSE: dict[str, Any] = yaml.safe_load((ROOT / "compose.yaml").read_text())


def test_compose_reads_nothing_beside_this_file() -> None:
    files = [
        path.name for path in ROOT.iterdir() if re.match(r"(docker-)?compose.*ya?ml$", path.name)
    ]
    assert files == ["compose.yaml"]  # Compose adds an override file by itself
    assert set(COMPOSE) == {"name", "services", "volumes"}


def test_every_port_is_on_this_computer_only() -> None:
    ports = [port for service in COMPOSE["services"].values() for port in service["ports"]]
    assert len(ports) == 3
    for port in ports:
        assert re.fullmatch(r"127\.0\.0\.1:\$\{\w+:-\d+\}:\d+", port), port


def test_nothing_goes_round_the_published_ports() -> None:
    for service in COMPOSE["services"].values():
        assert not {"network_mode", "privileged", "extends"} & set(service)


def test_outside_images_are_pinned() -> None:
    texts = [(ROOT / name).read_text() for name in ("compose.yaml",)]
    texts += [(ROOT / f"apps/{app}/Dockerfile").read_text() for app in ("api", "web")]
    used = [
        image
        for text in texts
        for image in re.findall(r"^(?:FROM|\s+image:) (?!research-floor-)(\S+)", text, re.MULTILINE)
        if image != "built"  # an earlier step of the same Dockerfile
    ]
    assert len(used) >= 3
    assert all(re.search(r"@sha256:[0-9a-f]{64}$", image) for image in used), used


def test_the_key_goes_to_the_api_only_and_never_into_the_tests_copy() -> None:
    holders = [
        name for name, service in COMPOSE["services"].items() if "ANTHROPIC" in str(service).upper()
    ]
    assert holders == ["api"]
    key = COMPOSE["services"]["api"]["environment"]["ANTHROPIC_API_KEY"]
    assert key == "${FLOOR_ANTHROPIC_API_KEY:-}"  # empty unless the owner set it in .env
    stack = (ROOT / "scripts/test_stack.sh").read_text()
    assert "\nexport FLOOR_AI_INVENTED=true FLOOR_ANTHROPIC_API_KEY=\n" in stack


def test_the_app_comes_back_by_itself_but_the_tests_copy_does_not() -> None:
    services = COMPOSE["services"].values()
    assert {service["restart"] for service in services} == {"${FLOOR_RESTART:-unless-stopped}"}
    stack = (ROOT / "scripts/test_stack.sh").read_text()
    assert re.search(r"^export FLOOR_DAILY_ON=false .*FLOOR_RESTART=no$", stack, re.MULTILINE)
