"""Пишет apk/version.json — по нему приложение понимает, что вышла новая версия."""
import hashlib
import json
import os
import sys

apk, out = sys.argv[1], sys.argv[2]
build = int(os.environ["BUILD"])
notes = (os.environ.get("NOTES") or "").strip().splitlines()
with open(apk, "rb") as f:
    sha = hashlib.sha256(f.read()).hexdigest()
with open(out, "w", encoding="utf-8") as f:
    json.dump({"version": f"2.0.{build}", "build": build, "file": os.path.basename(apk),
               "sha256": sha, "notes": notes[0][:200] if notes else ""}, f, ensure_ascii=False, indent=1)
