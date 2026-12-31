"""Build reproducible ZIPs from committed sources, then check the extracted payloads."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import time
import zipfile


ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "Windows": {"Install.ps1", "Service.ps1", "Uninstall.ps1"},
    "macOS-arm64": {"install.sh", "service.sh", "uninstall.sh", "macos.py"},
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build():
    sha = git("rev-parse", "HEAD").decode().strip()
    stamp = time.gmtime(int(git("show", "-s", "--format=%ct", sha)))[:6]
    with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", sha))) as archive:
        files = {f.name: archive.extractfile(f).read() for f in archive if f.isfile()}
    version = json.loads(files["plugins/codex-model-guard/.codex-plugin/plugin.json"])["version"]
    common = {"LICENSE", "README.md", "checksums.json", "docs/dashboard-light.png", "docs/dashboard-dark.png"}
    for row in json.loads(files["checksums.json"])["files"]:
        if digest(files[row["path"]]) != row["sha256"]:
            raise ValueError("Invalid manifest entry: "+row["path"])
        common.add(row["path"])
    common.update(p for p in files if p.startswith("tests/") and p.endswith(".py") and p!="tests/package.py")
    output = ROOT/"dist"
    output.mkdir(exist_ok=True)
    sums = []
    for system, extra in TARGETS.items():
        name = f"Codex-Model-Guard-{version}-{system}"
        package = output/(name+".zip")
        # Store verbatim. Versions of zlib on Windows and macOS can produce different bitstreams.
        with zipfile.ZipFile(package, "w") as out:
            for path in sorted(common | extra):
                if system == "Windows" and path == "tests/test_mac.py":
                    continue
                info = zipfile.ZipInfo(name+"/"+path, stamp)
                info.create_system = 3
                info.external_attr = (0o100755 if path.endswith(".sh") else 0o100644) << 16
                out.writestr(info, files[path])
        with zipfile.ZipFile(package) as check:
            if check.testzip() is not None:
                raise ValueError("CRC mismatch")
        sums.append(digest(package.read_bytes())+"  "+package.name)
        print(sums[-1])
    (output/"SHA256SUMS.txt").write_text("\n".join(sums)+"\n", encoding="ascii", newline="\n")
    return output, version


def extract(output, version, system):
    name = f"Codex-Model-Guard-{version}-{system}"
    with zipfile.ZipFile(output/(name+".zip")) as package:
        for info in package.infolist():
            dst = Path(package.extract(info, output))
            if info.filename.endswith(".sh"):
                if not info.external_attr >> 16 & 0o111:
                    raise ValueError("Missing executable bit")
                dst.chmod(0o755)
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as file:
        print("GUARD_PACKAGE="+str(output/name), file=file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ci-extract", choices=TARGETS)
    args = parser.parse_args()
    output, version = build()
    if args.ci_extract:
        extract(output, version, args.ci_extract)
