"""R9000P 2024 Tahoe performance guard: fail closed on wrong CPU topology, switch off known-wrong kexts,
and drop XhciPortLimit only once a real USB map is in place."""
import os
import plistlib
import tempfile
import unittest

from p1401 import engine, policy, ryzen_power, utbmap

BOARD = "LENOVO LNVNB161216"
CPU = "AMD Ryzen 9 7945HX"


def good_cfg():
    return {"NVRAM": {"Add": {}, "Delete": {}},
            "Kernel": {"Add": [{"BundlePath": "Lilu.kext", "Enabled": True},
                               {"BundlePath": "SMCProcessor.kext", "Enabled": True},
                               {"BundlePath": "CPUFriend.kext", "Enabled": True},
                               {"BundlePath": "AMDRyzenCPUPowerManagement.kext", "Enabled": True},
                               {"BundlePath": "WhateverGreen.kext", "Enabled": True},
                               {"BundlePath": "UTBMap.kext", "Enabled": True},
                               {"BundlePath": "UTBDefault.kext", "Enabled": False}],
                       "Patch": [{"Comment": "algrey | cpuid_cores_per_package | 10.13+",
                                  "Replace": bytes([0xB8, 16, 0, 0, 0]), "Enabled": True,
                                  "MinKernel": "17.0.0", "MaxKernel": "25.99.99"}],
                       "Quirks": {"ProvideCurrentCpuInfo": True, "XhciPortLimit": True}},
            "Booter": {"Quirks": {"DevirtualiseMmio": True, "SetupVirtualMap": True,
                                  "DisableVariableWrite": True},
                       "MmioWhitelist": [{"Address": 0xFF000000, "Enabled": True}]},
            "Misc": {}, "ACPI": {"Add": []}, "UEFI": {"Drivers": [], "Quirks": {}},
            "PlatformInfo": {"Generic": {}}}


def run(cfg, macos="25.1.0", board=BOARD):
    t = tempfile.mkdtemp()
    path = os.path.join(t, "config.plist")
    with open(path, "wb") as f:
        plistlib.dump(cfg, f)
    res = engine.BuildResult(ok=True, out_dir=t, macos_version=macos, hardware={
        "Motherboard": {"Name": board, "Chipset": "AMD", "Platform": "Laptop"},
        "CPU": {"Manufacturer": "AMD", "Processor Name": CPU, "Codename": "Dragon Range"},
            "GPU": {"NVIDIA GeForce RTX 4060 Laptop GPU": {"Manufacturer": "NVIDIA", "Device ID": "10DE-28E0", "Device Type": "Discrete GPU"}}})
    changes = policy.apply(path, res, engine.Policy())
    with open(path, "rb") as f:
        return plistlib.load(f), changes


class PerfGuard(unittest.TestCase):
    def test_good_build_passes_and_wrong_kexts_go_off(self):
        out, changes = run(good_cfg())
        add = {k["BundlePath"]: k["Enabled"] for k in out["Kernel"]["Add"]}
        self.assertTrue(add["Lilu.kext"])
        for name in ("SMCProcessor.kext", "CPUFriend.kext", "AMDRyzenCPUPowerManagement.kext", "WhateverGreen.kext"):
            self.assertFalse(add[name], name)
        self.assertFalse(out["Kernel"]["Quirks"]["XhciPortLimit"])   # real map in, patch off
        rules = [c["rule"] for c in changes]
        self.assertIn("legion-tahoe-perf-guard", rules)
        self.assertIn("legion-tahoe-usb-map", rules)

    def test_wrong_core_count_stops_the_build(self):
        cfg = good_cfg()
        cfg["Kernel"]["Patch"][0]["Replace"] = bytes([0xB8, 8, 0, 0, 0])
        with self.assertRaises(RuntimeError) as ctx:
            run(cfg)
        self.assertIn("does not carry 16", str(ctx.exception))

    def test_provide_current_cpu_info_off_stops_the_build(self):
        cfg = good_cfg()
        cfg["Kernel"]["Quirks"]["ProvideCurrentCpuInfo"] = False
        with self.assertRaises(RuntimeError):
            run(cfg)

    def test_patch_not_covering_tahoe_stops_the_build(self):
        cfg = good_cfg()
        cfg["Kernel"]["Patch"][0]["MaxKernel"] = "24.99.99"
        with self.assertRaises(RuntimeError):
            run(cfg)

    def test_sequoia_and_other_boards_are_not_guarded(self):
        cfg = good_cfg()
        cfg["Kernel"]["Patch"][0]["Replace"] = bytes([0xB8, 8, 0, 0, 0])
        out, changes = run(cfg, macos="24.6.0")          # untested recipe still changes nothing pre-Tahoe
        self.assertNotIn("legion-tahoe-perf-guard", [c["rule"] for c in changes])
        out, changes = run(cfg, board="ASUSTEK ROG STRIX G713PV_G713PV")
        self.assertNotIn("legion-tahoe-perf-guard", [c["rule"] for c in changes])

    def test_utbdefault_keeps_xhci_port_limit(self):
        cfg = good_cfg()
        for k in cfg["Kernel"]["Add"]:
            if k["BundlePath"] == "UTBMap.kext":
                k["Enabled"] = False
            if k["BundlePath"] == "UTBDefault.kext":
                k["Enabled"] = True
        out, _ = run(cfg)
        self.assertTrue(out["Kernel"]["Quirks"]["XhciPortLimit"])


class RyzenNotice(unittest.TestCase):
    def test_quiet_profile_is_named_a_throttle_not_a_fix(self):
        self.assertIn("not a performance fix", ryzen_power.NOTE)
        self.assertIn("leave it off", ryzen_power.NOTE)


class UtbMapImport(unittest.TestCase):
    def test_imported_map_turns_xhci_port_limit_off(self):
        with tempfile.TemporaryDirectory() as t:
            oc = os.path.join(t, "EFI", "OC")
            os.makedirs(os.path.join(oc, "Kexts"))
            cfg = {"Kernel": {"Add": [{"BundlePath": "USBToolBox.kext", "Enabled": True},
                                      {"BundlePath": "UTBDefault.kext", "Enabled": True}],
                              "Quirks": {"XhciPortLimit": True}}}
            with open(os.path.join(oc, "config.plist"), "wb") as f:
                plistlib.dump(cfg, f)
            src = os.path.join(t, "UTBMap.kext", "Contents")
            os.makedirs(src)
            with open(os.path.join(src, "Info.plist"), "wb") as f:
                plistlib.dump({"CFBundleIdentifier": "com.example.UTBMap",
                               "IOKitPersonalities": {"XHC": {"IOClass": "UTBMap", "ports": {"HS01": {"port": 1, "UsbConnector": 255}}}}}, f)
            changes = utbmap.apply(t, os.path.join(t, "UTBMap.kext"))
            with open(os.path.join(oc, "config.plist"), "rb") as f:
                out = plistlib.load(f)
            self.assertFalse(out["Kernel"]["Quirks"]["XhciPortLimit"])
            self.assertIn("XhciPortLimit off", changes[0]["after"])


if __name__ == "__main__":
    unittest.main()


class UtbMapRefusals(unittest.TestCase):
    def _map(self, ports):
        t = tempfile.mkdtemp()
        src = os.path.join(t, "UTBMap.kext", "Contents")
        os.makedirs(src)
        with open(os.path.join(src, "Info.plist"), "wb") as f:
            plistlib.dump({"CFBundleIdentifier": "com.example.UTBMap",
                           "IOKitPersonalities": {"XHC": {"ports": ports}}}, f)
        return os.path.join(t, "UTBMap.kext")

    def test_over_15_ports_refused(self):
        ports = {f"HS{i:02d}": {"port": i, "UsbConnector": 3} for i in range(1, 17)}
        with self.assertRaises(utbmap.Refused):
            utbmap.check(self._map(ports))

    def test_duplicate_port_number_refused(self):
        ports = {"HS01": {"port": 1}, "SS01": {"usb-port-number": 1}}
        with self.assertRaises(utbmap.Refused):
            utbmap.check(self._map(ports))

    def test_unknown_connector_type_refused(self):
        with self.assertRaises(utbmap.Refused):
            utbmap.check(self._map({"HS01": {"port": 1, "usb-port-type": 99}}))
