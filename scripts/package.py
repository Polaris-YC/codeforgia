"""Validate the portable and Codex plugin views and produce a local ZIP."""

import json
import os
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import yaml

root = Path(__file__).resolve().parents[1]
market = json.loads((root / ".agents/plugins/marketplace.json").read_text())
entry = market["plugins"][0]
bundle = root / entry["source"]["path"]
portable = json.loads((bundle / "plugin.json").read_text())
native = json.loads((bundle / ".codex-plugin/plugin.json").read_text())
project = tomllib.loads((bundle / "pyproject.toml").read_text())["project"]
assert portable["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
assert entry["name"] == native["name"] == portable["name"] == project["name"] == bundle.name
assert native["version"] == portable["version"] == project["version"]
assert native["interface"] == portable["extensions"]["com.openai"]["interface"]
assert os.access(bundle / "bin/forgia", os.X_OK)
skills = set()
for path in (bundle / native["skills"]).glob("*/SKILL.md"):
    prefix, front, body = path.read_text().split("---", 2)
    meta = yaml.safe_load(front)
    assert not prefix and body.strip() and meta["name"] == path.parent.name
    assert isinstance(meta["description"], str) and meta["description"].strip()
    skills.add(meta["name"])
assert skills == {"forge-run", "forge-harden", "forge-ratchet", "forge-audit"}
target = root / "dist" / f"{bundle.name}-{native['version']}.zip"
target.parent.mkdir(exist_ok=True)
files = [
    p
    for p in sorted(bundle.rglob("*"))
    if p.is_file() and not set(p.relative_to(bundle).parts) & {"__pycache__", ".venv", ".ruff_cache"}
]
with ZipFile(target, "w", ZIP_DEFLATED) as archive:
    for path in files:
        archive.write(path, path.relative_to(bundle))
with ZipFile(target) as archive:
    assert archive.testzip() is None
    for path in files:
        assert archive.read(str(path.relative_to(bundle))) == path.read_bytes()
print(target, len(files), "files", sorted(skills))
