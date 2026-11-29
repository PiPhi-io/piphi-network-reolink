from __future__ import annotations

import importlib.util
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_release_health_probe_treats_startup_reset_as_not_ready(monkeypatch) -> None:
    spec = importlib.util.spec_from_file_location(
        "qualify_release_image", ROOT / "scripts/qualify_release_image.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def reset(*_args, **_kwargs):
        raise ConnectionResetError("container is still starting")

    monkeypatch.setattr("urllib.request.urlopen", reset)
    assert module.http_status("http://127.0.0.1:1/health") == 0


def test_exact_release_metadata_and_governance_contract() -> None:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    settings = (ROOT / "src/piphi_network_reolink/settings.py").read_text(encoding="utf-8")
    version = manifest["version"]
    image = f"ghcr.io/piphi-io/piphi-network-reolink:{version}"
    assert version == project["version"] == "0.3.1"
    assert f'INTEGRATION_VERSION = "{version}"' in settings
    assert manifest["image"] == image
    assert manifest["runtime"]["linux"]["container"]["image"] == image
    marketplace = manifest["marketplace"]
    assert marketplace["quality_tier"] == "bronze"
    assert marketplace["governance"] == {
        "schema_version": 1,
        "publication_status": "beta",
        "rollout_percent": 1,
        "lifecycle_status": "active",
        "qualification": {"status": "unverified"},
    }


def test_container_and_release_workflow_enforce_supply_chain_contract() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    qualifier = (ROOT / "scripts/qualify_release_image.py").read_text(encoding="utf-8")
    assert re.search(r"^USER (?!0|root)\S+", dockerfile, re.MULTILINE)
    assert "HEALTHCHECK" in dockerfile
    assert "linux/amd64,linux/arm64" in workflow
    assert "provenance: mode=max" in workflow
    assert "sbom: true" in workflow
    assert "actions/attest@v4" in workflow
    assert "steps.build.outputs.digest" in workflow
    assert ".release-tooling/scripts/qualify_release_image.py" in workflow
    for requirement in ("@sha256:", "--read-only", "Healthcheck", "SBOM", "provenance", "401"):
        assert requirement in qualifier


def test_no_media_or_high_impact_control_enters_release_contract() -> None:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    catalog = json.loads((ROOT / "capability-catalog.json").read_text(encoding="utf-8"))
    assert set(manifest["commands"]) == {"refresh"}
    unavailable_actions = {
        action
        for group in catalog["groups"]
        if group["status"] != "implemented"
        for action in group["actions"]
    }
    assert not unavailable_actions & set(manifest["commands"])
