#!/usr/bin/env python3
"""Rebuild the R9000P 2024 one-click package: official 1401 v3.4.1 Windows
zip + this repo's optimized engine overlay + oneclick scripts/manual.
Output is a single complete zip (no split volumes)."""
import hashlib, json, os, shutil, sys, urllib.request, zipfile

OFFICIAL_URL = "https://github.com/nullmoth/1401/releases/download/v3.4.1/1401-Windows-3.4.1.zip"
OFFICIAL_SHA256 = "b7d029afd41fb7f82e1b1310b664053f8a77145c6bdc636b27018f4adc4f7045"
OVERLAY = [
    "NOTICE.md",
    "p1401/community.py", "p1401/community_refresh.py", "p1401/diagnose.py",
    "p1401/efi_rules.json", "p1401/engine.py", "p1401/fullinstaller.py",
    "p1401/guide.py", "p1401/licenses.json", "p1401/loc.py",
    "p1401/machine_recipes.json", "p1401/mirror.json",
    "p1401/mirror_rerecord.py", "p1401/netsupport.py", "p1401/nullmoth.py",
    "p1401/offline_bundle.py", "p1401/policy.py", "p1401/ryzen_power.py",
    "p1401/tls.py", "p1401/utbmap.py", "p1401/tahoe_audio.py",
]
ONECLICK = ["0-先看我-傻瓜安装手册.md", "1-一键开始.bat",
            "2-拷EFI到内置盘.command", "preflight.ps1"]

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def main():
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    work = sys.argv[1] if len(sys.argv) > 1 else os.path.join(repo, "rebuild-work")
    official = os.environ.get("OFFICIAL_ZIP") or os.path.join(work, "1401-Windows-3.4.1.zip")
    os.makedirs(work, exist_ok=True)
    if not os.path.exists(official):
        print("downloading", OFFICIAL_URL)
        urllib.request.urlretrieve(OFFICIAL_URL, official)
    digest = sha256(official)
    if digest != OFFICIAL_SHA256:
        sys.exit(f"official zip sha256 mismatch: {digest}")
    stage = os.path.join(work, "1401-oneclick-R9000P2024")
    if os.path.exists(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)
    with zipfile.ZipFile(official) as z:
        z.extractall(stage)  # contains 1401/
    app = os.path.join(stage, "1401", "engine", "app")
    for rel in OVERLAY:
        dst = os.path.join(app, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(repo, rel), dst)
    # regenerate BUILD-MANIFEST file hashes
    manifest_path = os.path.join(stage, "1401", "BUILD-MANIFEST.json")
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    files = {}
    base = os.path.join(stage, "1401")
    for dp, dn, fn in os.walk(base):
        for f in fn:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, base).replace(os.sep, "/")
            if rel != "BUILD-MANIFEST.json":
                files[rel] = sha256(p)
    manifest["files"] = dict(sorted(files.items()))
    manifest["overlay_note"] = ("R9000P 2024 optimized overlay on official v3.4.1; "
                                "exe/Python/drivers/Mac app unchanged; hashes "
                                "recomputed for overlay files.")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    for name in ONECLICK:
        shutil.copyfile(os.path.join(repo, "oneclick", name),
                        os.path.join(stage, name))
    out = os.path.join(work, "1401-oneclick-R9000P2024.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dp, dn, fn in os.walk(stage):
            for f in sorted(fn):
                p = os.path.join(dp, f)
                z.write(p, os.path.relpath(p, work))
    print(out, os.path.getsize(out), sha256(out))

if __name__ == "__main__":
    main()
