"""macOS 26 native audio for the Legion R9000P 2024 class (ALC3306, reported as ALC287 10EC-0287).

Tahoe removed AppleHDA, so AppleALC alone has nothing to patch and the default build leaves analog audio to
NMXAudio, which on Lenovo AMD laptops is reported to miss the speaker EAPD/COEF initialisation (headphone jack
only). The native stack is restored by SimpleHDA (OpenCore/Lilu injection, no root patch) with external AppleALC
layout 13 - the layout added for the Legion 5 Pro (R9000p) whose pin map matches this board's BIOS pin defaults
(speaker 0x14, headphone 0x21, internal mic 0x12, headset mic 0x19). NMXAudio stays for NVIDIA HDMI/DP only
(nmxaudio=2, as reported on a Lenovo AMD Tahoe build; not in NullMoth's own docs, so the guide tells the user
how to verify which controller each driver bound).

Gated hard: this exact board+CPU, the 10EC-0287 codec in the scan, Darwin 25 exactly, and the experimental-drivers
opt-in (SimpleHDA states no licence and embeds Apple components, so 1401 never bundles or mirrors it - the
upstream builder fetches it from its author at build time on the user's PC, only for this opted-in machine).
Every other machine keeps the previous behaviour exactly.
"""
LAYOUT = 13
CODEC_IDS = ("10EC-0287", "10EC0287")
BOARDS = ("LNVNB161216",)
CPU = "7945HX"


def _text(hardware, section, key):
    return str(((hardware or {}).get(section) or {}).get(key) or "")


def is_this_machine(hardware):
    board = _text(hardware, "Motherboard", "Name").upper()
    cpu = _text(hardware, "CPU", "Processor Name").upper()
    import re
    return any(b in board for b in BOARDS) and bool(re.search(r"(?<![A-Z0-9])" + CPU + r"(?![A-Z0-9])", cpu))


def has_codec(hardware):
    for props in ((hardware or {}).get("Sound") or {}).values():
        if not isinstance(props, dict):
            continue
        for key in ("Device ID", "Codec ID"):
            if str(props.get(key) or "").upper().replace(":", "-") in CODEC_IDS:
                return True
    return False


def wants(hardware, darwin_major, experimental):
    """True only for the opted-in R9000P 2024 class on Tahoe with the ALC287 codec actually scanned."""
    return bool(experimental) and int(darwin_major or 0) == 25 \
        and is_this_machine(hardware) and has_codec(hardware)


def apply_config(cfg, nv, change):
    """Atomic config side: alcid=13 + nmxaudio=2, DisableLinkeditJettison, layout-id aligned, kext order
    Lilu -> AppleALC -> SimpleHDA. Caller checks wants() and that both kexts are enabled."""
    args = [a for a in (nv.get("boot-args") or "").split()
            if not a.startswith(("alcid=", "nmxaudio=", "shdaid="))]
    args += [f"alcid={LAYOUT}", "nmxaudio=2"]
    if nv.get("boot-args") != " ".join(args):
        change("tahoe-audio-args", nv.get("boot-args") or "", " ".join(args),
               "ALC287 layout 13 for speakers/headphone/mics; NMXAudio restricted to NVIDIA HDMI/DP")
        nv["boot-args"] = " ".join(args)
    quirks = cfg.setdefault("Kernel", {}).setdefault("Quirks", {})
    if quirks.get("DisableLinkeditJettison") is not True:
        change("tahoe-audio-jettison", str(quirks.get("DisableLinkeditJettison")), "True",
               "SimpleHDA requires DisableLinkeditJettison (its README); pinned so Sample.plist drift cannot drop it")
        quirks["DisableLinkeditJettison"] = True
    add = cfg.get("DeviceProperties", {}).get("Add", {})
    for path, props in add.items():
        if isinstance(props, dict) and any(x in str(props.get("model","")).upper() for x in ("HDMI","DISPLAYPORT"," DP ")):
            continue  # never rewrite HDMI/DP audio layout
        # Only the analog codec's own entry: a layout-id elsewhere (GPU/NVIDIA HDMI with a
        # missing or renamed model) is not ours to rewrite.
        model = str(props.get("model","")).upper() if isinstance(props, dict) else ""
        if not any(x in model for x in ("ALC", "REALTEK", "HDA", "AUDIO")):
            continue
        if isinstance(props, dict) and "layout-id" in props and props["layout-id"] != LAYOUT.to_bytes(4, "little"):
            change("tahoe-audio-layout-id", f"{path} {props['layout-id']!r}", str(LAYOUT),
                   "layout-id must agree with alcid=13 (the builder otherwise picks a layout at random)")
            props["layout-id"] = LAYOUT.to_bytes(4, "little")
    kadd = cfg["Kernel"]["Add"]
    rank = {"Lilu.kext": 0, "AppleALC.kext": 1, "SimpleHDA.kext": 2}
    base = lambda k: str(k.get("BundlePath") or "").split("/")[-1]
    trio = [k for k in kadd if base(k) in rank]
    if len(trio) == 3:
        ordered = sorted(trio, key=lambda k: rank[base(k)])
        if trio != ordered:
            rest = [k for k in kadd if base(k) not in rank]
            cfg["Kernel"]["Add"] = ordered + rest
            change("tahoe-audio-kext-order", ",".join(k["BundlePath"] for k in trio),
                   "Lilu,AppleALC,SimpleHDA", "external AppleALC patches, SimpleHDA restores AppleHDA (its README)")
    for k in kadd:
        if base(k) == "SimpleHDA.kext" and (k.get("MinKernel") != "25.0.0" or k.get("MaxKernel") != "25.99.99"):
            k["MinKernel"], k["MaxKernel"] = "25.0.0", "25.99.99"
            change("tahoe-audio-minkernel", "", "25.0.0-25.99.99", "SimpleHDA is Tahoe-only")


CODEC_ID = 0x10EC0287
# Upstream AppleALC 1.9.9 (ff01db2) ALC287 layout 13 WakeConfigData re-enables only the headphone
# EAPD (pin 0x21: 02170c02); the speaker EAPD (pin 0x14: 01470c02, present in ConfigData) is
# missing, so speakers can stay silent after sleep/wake. Layout 21 for the same codec wakes both.
WAKE_UPSTREAM = bytes.fromhex("02170c02")
WAKE_FIXED = bytes.fromhex("01470c02" "02170c02")


def patch_applealc_wake(oc_dir, bundle_path, change):
    """Build-time fix on this PC's own EFI: add the speaker EAPD verb to AppleALC layout 13's
    WakeConfigData (AppleALC WakeVerbReinit replays it on wake; SimpleHDA external mode leaves
    pin-config to the external AppleALC). Fail-closed: an unexpected AppleALC build stops the
    build instead of silently shipping the wake bug. Idempotent."""
    import os
    import plistlib
    path = os.path.join(oc_dir, "Kexts", bundle_path, "Contents", "Info.plist")
    if not os.path.isfile(path):
        raise ValueError(f"AppleALC Info.plist not found at {path}; cannot apply the ALC287 wake fix")
    with open(path, "rb") as fh:
        info = plistlib.load(fh)
    entries = []
    for pers in (info.get("IOKitPersonalities") or {}).values():
        if isinstance(pers, dict):
            entries += [e for e in (pers.get("HDAConfigDefault") or [])
                        if isinstance(e, dict) and e.get("CodecID") == CODEC_ID and e.get("LayoutID") == LAYOUT]
    if len(entries) != 1:
        raise ValueError(f"expected exactly one ALC287 layout {LAYOUT} entry in AppleALC, found {len(entries)}; "
                         "refusing to guess")
    entry = entries[0]
    if entry.get("WakeVerbReinit") is not True:
        raise ValueError("ALC287 layout 13 WakeVerbReinit is not true in this AppleALC build; "
                         "the wake fix would not replay, refusing to ship it silently")
    wake = entry.get("WakeConfigData")
    if wake == WAKE_FIXED:
        return
    if wake != WAKE_UPSTREAM:
        raise ValueError(f"ALC287 layout 13 WakeConfigData is {wake.hex() if isinstance(wake, bytes) else wake!r}, "
                         f"not the known upstream {WAKE_UPSTREAM.hex()}; refusing to patch an unknown build")
    entry["WakeConfigData"] = WAKE_FIXED
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        plistlib.dump(info, fh)
    os.replace(tmp, path)
    change("tahoe-audio-wake-eapd", WAKE_UPSTREAM.hex(), WAKE_FIXED.hex(),
           "upstream layout 13 wakes only headphone EAPD (0x21); add speaker EAPD (0x14) so "
           "speakers survive sleep/wake (this PC's EFI only, AppleALC itself is not redistributed)")
