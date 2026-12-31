"""Rebuild the installation manifest from version-controlled plugin files."""
from pathlib import Path
import hashlib
import json
import subprocess

root = Path(__file__).resolve().parents[1]
names = subprocess.check_output(
    ["git", "ls-files", "-z", "--", ".agents/plugins/marketplace.json", "plugins/codex-model-guard/"],
    cwd=root,
).decode("utf-8").strip("\0").split("\0")
if ".agents/plugins/marketplace.json" not in names or len(names) < 2:
    raise SystemExit("Stage the plugin and marketplace files first")
files = []
for name in sorted(names):
    path = root / name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root):
        raise SystemExit(f"Unexpected package path: {name}")
    files.append({"path": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
(root / "checksums.json").write_text(json.dumps({"files": files}, indent=2)+"\n", encoding="utf-8", newline="\n")
print(f"Verified package paths, indexed {len(files)} files")
