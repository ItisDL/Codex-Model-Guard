"""Cross-platform adapter for the matching MIT-licensed ModelTrace v6 artifacts."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess

BASE = Path(__file__).resolve().parent / "bank"
BANK_SHA = "8d5484b9e67df606d9bf00e59525be43c03386760176a13c42d92d37f723334a"
ENGINE_SHA = "9157015eff889a6dbd8c3a926947610a007609918cc34bbd3d6aa2dc5baa59bf"


def node_path():
    # launchd and Codex MCP processes may not inherit the interactive shell PATH.
    candidates = [
        os.environ.get("CODEX_MODEL_GUARD_NODE"),
        str(Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"),
        shutil.which("node"),
        shutil.which("node.exe"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    raise ValueError("NODE_UNAVAILABLE")


def load_bank(path):
    if Path(path).resolve() != BASE/"unified_bank.json":
        raise ValueError("BANK_PATH")
    meta = json.loads((BASE/"provenance.json").read_bytes())
    for name, digest in (("unified_bank.json", BANK_SHA), ("fingerprint-core.mjs", ENGINE_SHA)):
        data = (BASE/name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("BANK_INTEGRITY")
    if meta.get("sha256") != BANK_SHA or meta.get("scorer_sha256") != ENGINE_SHA or not (BASE/"score.mjs").is_file():
        raise ValueError("BANK_METADATA")
    node_path()
    return meta


def analyze_global_outputs(outputs, bank):
    if not outputs or not any(item.get("text") for item in outputs):
        raise ValueError("NO_SAMPLE")
    env = {k:v for k,v in os.environ.items() if k.upper() in (
        "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "USERPROFILE", "HOME", "PATH", "LANG", "LC_ALL")}
    try:
        proc = subprocess.run([node_path(), str(BASE/"score.mjs")], cwd=BASE, env=env, timeout=30,
                              input=json.dumps(outputs, ensure_ascii=True), capture_output=True,
                              encoding="utf-8", errors="replace", creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if proc.returncode:
            raise ValueError("NO_SAMPLE" if "没有可用回答" in proc.stderr else "SCORER_ERROR")
        result = json.loads(proc.stdout)
        rows = result["results"]
        unknown = result["unknown_probability"]
        probs = [r["probability"] for r in rows] + [unknown]
        if (len(rows)!=len(bank["models"]) or {r["model"] for r in rows}!=set(bank["models"])
                or result.get("bank_built_at")!=bank["bank_built_at"]
                or not all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1 for v in probs)
                or not math.isclose(math.fsum(probs),1,abs_tol=1e-6)
                or not 1<=result["used_outputs"]<=len(outputs)):
            raise ValueError("SCORE_INVALID")
        return result
    except (OSError, KeyError, TypeError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        raise ValueError("SCORER_ERROR") from exc


if __name__=="__main__":
    import sys
    if sys.argv[1:] != ["--check"]:
        raise SystemExit("usage: modeltrace_core.py --check")
    meta = load_bank(BASE/"unified_bank.json")
    result = analyze_global_outputs([dict(text=json.dumps(list(range(1,326))),expected_count=325)],meta)
    print("Offline v6 check OK:",len(result["results"]),"models",result["bank_built_at"])
