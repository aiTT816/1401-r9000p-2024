"""AirportMtkWlan (MT7922/RZ616) config rules: DisableIoMapper on (the engine leaves it off on AMD, and the
kext never attaches then), Min/MaxKernel pinned to the build's macOS, SimpleMtkWlan never beside it."""
import os
import plistlib
import tempfile
import unittest

from p1401 import engine, policy


def build(macos_version, kexts):
    t = tempfile.mkdtemp()
    path = os.path.join(t, "config.plist")
    cfg = {"NVRAM": {"Add": {}, "Delete": {}},
           "Kernel": {"Add": [{"BundlePath": f"{k}.kext", "Enabled": True} for k in kexts],
                      "Patch": [], "Quirks": {"DisableIoMapper": False}},   # what the engine writes on AMD
           "Booter": {"Quirks": {}}, "Misc": {}, "ACPI": {"Add": [], "Delete": []},
           "UEFI": {"Drivers": [], "Quirks": {}}, "PlatformInfo": {"Generic": {}}}
    with open(path, "wb") as f:
        plistlib.dump(cfg, f)
    res = engine.BuildResult(ok=True, out_dir=t, macos_version=macos_version, hardware={
        "Motherboard": {"Name": "LENOVO 83F0", "Chipset": "", "Platform": "Laptop"},
        "CPU": {"Manufacturer": "AMD", "Processor Name": "AMD Ryzen 9 7945HX", "Codename": "Dragon Range"},
        "GPU": {}, "Network": {"Wi-Fi": {"Device ID": "14C3-7922"}}})
    policy.apply(path, res, engine.Policy())
    return plistlib.load(open(path, "rb"))


class MtkWlanPolicy(unittest.TestCase):
    def test_sequoia_forces_iomapper_off_and_pins_the_kernel_range(self):
        cfg = build("24.6.0", ["Lilu", "AirportMtkWlan", "SimpleMtkWlan"])
        self.assertIs(cfg["Kernel"]["Quirks"]["DisableIoMapper"], True)
        add = {k["BundlePath"]: k for k in cfg["Kernel"]["Add"]}
        self.assertEqual((add["AirportMtkWlan.kext"]["MinKernel"], add["AirportMtkWlan.kext"]["MaxKernel"]),
                         ("24.2.0", "24.99.99"))
        self.assertFalse(add["SimpleMtkWlan.kext"]["Enabled"])

    def test_tahoe_pins_the_tahoe_range(self):
        cfg = build("25.0.0", ["AirportMtkWlan"])
        add = {k["BundlePath"]: k for k in cfg["Kernel"]["Add"]}
        self.assertEqual((add["AirportMtkWlan.kext"]["MinKernel"], add["AirportMtkWlan.kext"]["MaxKernel"]),
                         ("25.0.0", "25.99.99"))
        self.assertIs(cfg["Kernel"]["Quirks"]["DisableIoMapper"], True)

    def test_without_the_kext_nothing_changes(self):
        cfg = build("24.6.0", ["Lilu"])
        self.assertIs(cfg["Kernel"]["Quirks"]["DisableIoMapper"], False)


if __name__ == "__main__":
    unittest.main()
