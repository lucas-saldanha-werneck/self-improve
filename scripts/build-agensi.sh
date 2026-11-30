#!/usr/bin/env bash
# Builds dist/agensi/self-improve.zip from agensi/ (the read-only marketplace edition).
# The package holds only what the buyer's agent needs: SKILL.md and scripts/. LISTING.md is the text for the
# submission form and stays out. The ZIP is reproducible (sorted names, fixed timestamps) and text only.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$(command -v python3 || command -v python)"
"$PY" - "$ROOT" <<'PY'
import os, sys, zipfile
root = sys.argv[1]
src = os.path.join(root, "agensi")
out_dir = os.path.join(root, "dist", "agensi")
out = os.path.join(out_dir, "self-improve.zip")
files = ["SKILL.md"] + sorted(
    os.path.join("scripts", n) for n in os.listdir(os.path.join(src, "scripts")) if n.endswith(".py"))
for rel in files:
    data = open(os.path.join(src, rel), "rb").read()
    data.decode("utf-8")  # text only: fails loudly on anything binary
    if rel.endswith(".py"):
        compile(data, rel, "exec")
os.makedirs(out_dir, exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for rel in files:
        info = zipfile.ZipInfo(rel.replace(os.sep, "/"), date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        # LF line endings whatever the checkout did (Windows git may hand us CRLF)
        z.writestr(info, open(os.path.join(src, rel), "rb").read().replace(b"\r\n", b"\n"))
size = os.path.getsize(out)
if size > 50 * 1024 * 1024:
    sys.exit(f"{out} is {size} bytes, over the 50 MB limit")
print(f"{os.path.relpath(out, root)} {size} bytes: " + ", ".join(f.replace(os.sep, "/") for f in files))
PY
