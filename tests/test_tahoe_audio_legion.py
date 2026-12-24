"""R9000P 2024 native Tahoe audio: gate, keep-choice, config atoms, wake EAPD patch. Other machines unchanged."""
import os, plistlib, tempfile, unittest

from p1401 import engine, tahoe_audio

HW = {"Motherboard": {"Name": "LENOVO LNVNB161216"},
      "CPU": {"Processor Name": "AMD Ryzen 9 7945HX"},
      "Sound": {"Realtek ALC287": {"Device ID": "10EC-0287", "Bus Type": "HDAUDIO"}}}


class Gate(unittest.TestCase):
    def test_opted_in_tahoe_legion_with_codec(self):
        self.assertTrue(tahoe_audio.wants(HW, 25, True))

    def test_no_opt_in_no_native_path(self):
        self.assertFalse(tahoe_audio.wants(HW, 25, False))

    def test_sequoia_keeps_applealc_path(self):
        self.assertFalse(tahoe_audio.wants(HW, 24, True))

    def test_other_board_or_cpu_or_codec(self):
        for hw in ({**HW, "Motherboard": {"Name": "ASUSTEK ROG"}},
                   {**HW, "CPU": {"Processor Name": "AMD Ryzen 7 7745HX"}},
                   {**HW, "Sound": {"Realtek": {"Device ID": "10EC-0897"}}}):
            self.assertFalse(tahoe_audio.wants(hw, 25, True), hw)

    def test_codec_id_without_dash(self):
        hw = {**HW, "Sound": {"Realtek": {"Codec ID": "10EC0287"}}}
        self.assertTrue(tahoe_audio.wants(hw, 25, True))


class KeepChoice(unittest.TestCase):
    def kexts(self):
        class K:
            def __init__(self): self.checked = True
        return {"SimpleHDA": K(), "AppleALC": K()}

    def run_choice(self, choice, monkeypatch_idx):
        kexts = [self.kexts()["SimpleHDA"], self.kexts()["AppleALC"]]
        import sys, types
        mod = types.ModuleType("Scripts.datasets.kext_data")
        mod.kext_index_by_name = monkeypatch_idx
        pkg = types.ModuleType("Scripts"); ds = types.ModuleType("Scripts.datasets")
        old = {k: sys.modules.get(k) for k in ("Scripts", "Scripts.datasets", "Scripts.datasets.kext_data")}
        sys.modules.update({"Scripts": pkg, "Scripts.datasets": ds, "Scripts.datasets.kext_data": mod})
        try:
            engine._tahoe_audio_keep_choice(kexts, choice)
        finally:
            for k, v in old.items():
                if v is None: sys.modules.pop(k, None)
                else: sys.modules[k] = v
        return [k.checked for k in kexts]

    def test_simplehda_keeps_both(self):
        self.assertEqual(self.run_choice("simplehda", {"SimpleHDA": 0, "AppleALC": 1}), [True, True])

    def test_default_still_strips_both(self):
        self.assertEqual(self.run_choice("voodoohda", {"SimpleHDA": 0, "AppleALC": 1}), [False, False])


class ConfigAtoms(unittest.TestCase):
    def test_apply_config(self):
        cfg = {"Kernel": {"Quirks": {"DisableLinkeditJettison": False},
                          "Add": [{"BundlePath": "SimpleHDA.kext", "Enabled": True},
                                  {"BundlePath": "WhateverGreen.kext", "Enabled": True},
                                  {"BundlePath": "AppleALC.kext", "Enabled": True},
                                  {"BundlePath": "Lilu.kext", "Enabled": True}]},
               "DeviceProperties": {"Add": {"PciRoot(0x0)/Pci(0x1,0x1)": {"layout-id": (21).to_bytes(4, "little"), "model": "Realtek ALC287 Audio"},"PciRoot(0x0)/Pci(0x1,0x0)": {"layout-id": (21).to_bytes(4, "little"), "model": "NVIDIA HDMI"}}}} 
        nv = {"boot-args": "-v alcid=21 nmxaudio=1 shdaid=11"}
        changes = []
        tahoe_audio.apply_config(cfg, nv, lambda *a: changes.append(a))
        self.assertEqual(nv["boot-args"], "-v alcid=13 nmxaudio=2")
        self.assertTrue(cfg["Kernel"]["Quirks"]["DisableLinkeditJettison"])
        self.assertEqual(cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x1,0x1)"]["layout-id"],
                         (13).to_bytes(4, "little"))
        order = [k["BundlePath"] for k in cfg["Kernel"]["Add"]]
        self.assertEqual(order[:3], ["Lilu.kext", "AppleALC.kext", "SimpleHDA.kext"])
        simple = next(k for k in cfg["Kernel"]["Add"] if k["BundlePath"] == "SimpleHDA.kext")
        self.assertEqual(simple["MinKernel"], "25.0.0")
        # idempotent
        n = len(changes)
        tahoe_audio.apply_config(cfg, nv, lambda *a: changes.append(a))
        self.assertEqual(len(changes), n)


class WakeEapd(unittest.TestCase):
    def make(self, wake, reinit=True, entries=1):
        d = tempfile.mkdtemp()
        oc = os.path.join(d, "OC")
        kdir = os.path.join(oc, "Kexts", "AppleALC.kext", "Contents")
        os.makedirs(kdir)
        entry = {"CodecID": 0x10EC0287, "LayoutID": 13, "WakeConfigData": wake, "WakeVerbReinit": reinit}
        info = {"IOKitPersonalities": {"as.vit9696.AppleALC": {"HDAConfigDefault": [dict(entry) for _ in range(entries)]}}}
        with open(os.path.join(kdir, "Info.plist"), "wb") as fh:
            plistlib.dump(info, fh)
        return oc, os.path.join(kdir, "Info.plist")

    def read_wake(self, path):
        with open(path, "rb") as fh:
            return plistlib.load(fh)["IOKitPersonalities"]["as.vit9696.AppleALC"]["HDAConfigDefault"][0]["WakeConfigData"]

    def test_adds_speaker_eapd_and_idempotent(self):
        oc, path = self.make(bytes.fromhex("02170c02"))
        changes = []
        tahoe_audio.patch_applealc_wake(oc, "AppleALC.kext", lambda *a: changes.append(a))
        self.assertEqual(self.read_wake(path), bytes.fromhex("01470c0202170c02"))
        self.assertEqual(len(changes), 1)
        tahoe_audio.patch_applealc_wake(oc, "AppleALC.kext", lambda *a: changes.append(a))
        self.assertEqual(len(changes), 1)

    def test_unknown_build_fails_closed(self):
        for wake, reinit, entries in ((bytes.fromhex("01970724"), True, 1),
                                      (bytes.fromhex("02170c02"), False, 1),
                                      (bytes.fromhex("02170c02"), True, 2)):
            oc, _ = self.make(wake, reinit, entries)
            with self.assertRaises(ValueError):
                tahoe_audio.patch_applealc_wake(oc, "AppleALC.kext", lambda *a: None)

    def test_missing_kext_fails_closed(self):
        with self.assertRaises(ValueError):
            tahoe_audio.patch_applealc_wake(tempfile.mkdtemp(), "AppleALC.kext", lambda *a: None)


if __name__ == "__main__":
    unittest.main()
