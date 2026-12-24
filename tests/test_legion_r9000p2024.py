"""Lenovo Legion R9000P 2024 class (board LNVNB161216, Ryzen 9 7945HX, RTX 4060/4070 Laptop, MT7922 swapped in).

No boot of this class is confirmed, so its recipe is untested/guide-only: it must not change a config, and the
install guide must carry what the first installer needs - discrete-GPU (dGPU) display mode because the Radeon
610M has no macOS acceleration, Above 4G / Resizable BAR for the NVIDIA driver, the MT7922 experimental-driver
opt-in warning keyed on the card's actual PCI ID (14C3-7922 is driven, the RZ616 variant 14C3-0616 is not on
macOS 15), the AMD 16-core patch check, and a separate disk with a backup. The corpus arms pin the recipe to
the field scans of this board+CPU instead of a guessed board name.
"""
import gzip
import json
import os
import plistlib
import tempfile
import unittest
from unittest import mock

from p1401 import community, engine, guide, netsupport, policy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOARD = "LENOVO LNVNB161216"
CPU = "AMD Ryzen 9 7945HX"


def report(gpu_id="10DE-28E0", gpu_name="NVIDIA GeForce RTX 4060 Laptop GPU", wifi_id="14C3-7922", igpu=False,
           board=BOARD, cpu=CPU):
    gpus = {gpu_name: {"Manufacturer": "NVIDIA", "Device ID": gpu_id, "Device Type": "Discrete GPU"}}
    if igpu:
        gpus["AMD Radeon(TM) 610M"] = {"Manufacturer": "AMD", "Device ID": "1002-164E",
                                       "Device Type": "Integrated GPU"}
    return {"Motherboard": {"Name": board, "Platform": "Laptop", "Chipset": "AMD"},
            "CPU": {"Manufacturer": "AMD", "Processor Name": cpu, "Codename": "Dragon Range", "Core Count": "16"},
            "BIOS": {"Firmware Type": "UEFI", "Secure Boot": "Disabled"},
            "GPU": gpus,
            "Network": {"MediaTek Wi-Fi 6E MT7922": {"Device ID": wifi_id, "Bus Type": "PCI"},
                        "Realtek PCIe GbE Family Controller": {"Device ID": "10EC-8168", "Bus Type": "PCI"}}}


NV_CONFIG = {"NVRAM": {"Add": {guide.NVRAM_APPLE: {"boot-args": "-v nvfb=1 nvaccel=1"}}}, "Kernel": {"Quirks": {}}}


def guide_text(rep, config=None):
    return guide.render_text(guide.build_guide(rep, config or NV_CONFIG, bitlocker="Off"))


class RecipeMatching(unittest.TestCase):
    def test_the_legion_board_and_cpu_match_whichever_rtx_is_fitted(self):
        for gpu_id, name in (("10DE-28E0", "NVIDIA GeForce RTX 4060 Laptop GPU"),
                             ("10DE-2860", "NVIDIA GeForce RTX 4070 Laptop GPU")):
            r = guide._recipe(report(gpu_id, name))
            self.assertIsNotNone(r, name)
            self.assertEqual(r["id"], "lenovo-legion-r9000p-2024-7945hx")
            self.assertEqual(r["status"], "untested")
            self.assertEqual(r["amd_cores_per_package"], 16)

    def test_a_7945hx_on_another_board_is_not_this_recipe(self):
        # the corpus also holds this CPU in a VMware guest and an ASUS ROG: neither is a Legion
        for board in ("VMWARE, 440BX DESKTOP REFERENCE PLATFORM", "ASUSTEK ROG STRIX G713PV_G713PV"):
            self.assertIsNone(policy.matching_recipe(board, CPU), board)

    def test_the_same_board_with_another_cpu_is_not_this_recipe(self):
        self.assertIsNone(policy.matching_recipe(BOARD, "AMD Ryzen 7 7745HX"))


class UntestedChangesNoConfig(unittest.TestCase):
    def build(self, experimental):
        t = tempfile.mkdtemp()
        path = os.path.join(t, "config.plist")
        cfg = {"NVRAM": {"Add": {}, "Delete": {}},
               "Kernel": {"Add": [], "Quirks": {"ProvideCurrentCpuInfo": False},
                          "Patch": [{"Comment": "algrey | cpuid_cores_per_package | 10.13+",
                                     "Replace": bytes([0xB8, 8, 0, 0, 0]), "Enabled": True}]},
               "Booter": {"Quirks": {"DevirtualiseMmio": False, "SetupVirtualMap": False}},
               "Misc": {}, "ACPI": {"Add": []}, "UEFI": {"Drivers": [], "Quirks": {}},
               "PlatformInfo": {"Generic": {}}}
        with open(path, "wb") as f:
            plistlib.dump(cfg, f)
        res = engine.BuildResult(ok=True, out_dir=t, macos_version="24.6.0", hardware={
            "Motherboard": {"Name": BOARD, "Chipset": "AMD", "Platform": "Laptop"},
            "CPU": {"Manufacturer": "AMD", "Processor Name": CPU, "Codename": "Dragon Range"}, "GPU": {}})
        pol = engine.Policy()
        pol.experimental_drivers = experimental
        changes = policy.apply(path, res, pol)
        with open(path, "rb") as f:
            out = plistlib.load(f)
        return out, [c for c in changes if c["rule"] == "machine-recipe"]

    def test_an_untested_recipe_applies_nothing_even_with_experimental_drivers_on(self):
        for experimental in (False, True):
            out, ch = self.build(experimental)
            self.assertEqual(ch, [], experimental)
            self.assertFalse(out["Kernel"]["Quirks"]["ProvideCurrentCpuInfo"])
            self.assertEqual(out["Kernel"]["Patch"][0]["Replace"][1], 8)

    def test_an_opt_in_recipe_applies_only_when_experimental_drivers_are_on(self):
        recipe = {"id": "x", "title": "X", "boards": ["LNVNB161216"], "cpus": ["7945HX"], "status": "opt-in",
                  "source": "test", "why": "test", "kernel_quirks": {"ProvideCurrentCpuInfo": True},
                  "amd_cores_per_package": 16}
        with mock.patch.object(policy, "_machine_recipes", return_value=[recipe]):
            out, ch = self.build(False)
            self.assertEqual(ch, [])
            self.assertFalse(out["Kernel"]["Quirks"]["ProvideCurrentCpuInfo"])
            out, ch = self.build(True)
            self.assertTrue(out["Kernel"]["Quirks"]["ProvideCurrentCpuInfo"])
            self.assertEqual(out["Kernel"]["Patch"][0]["Replace"][1], 16)
            self.assertEqual(len(ch), 2)


class GuideLines(unittest.TestCase):
    def test_the_guide_requires_dgpu_mode_and_says_why(self):
        text = guide_text(report())
        self.assertIn("Display mode / GPU Working Mode", text)
        self.assertIn("dGPU mode (discrete GPU only, direct connection)** (must)", text)
        self.assertIn("610M has no macOS graphics acceleration", text)
        self.assertIn("scan shows only the discrete GPU", text)

    def test_a_hybrid_scan_is_told_to_switch_and_scan_again(self):
        text = guide_text(report(igpu=True))
        self.assertIn("still shows the integrated GPU", text)
        self.assertIn("hybrid mode, switch and scan again", text)

    def test_above_4g_and_rebar_are_required_once_not_twice(self):
        text = guide_text(report())   # nvfb config: the generic NVIDIA lines already cover both
        self.assertEqual(text.count("Above 4G Decoding -> On"), 1)
        self.assertEqual(text.count("Resizable BAR / Re-Size BAR -> On"), 1)
        bare = {"NVRAM": {"Add": {guide.NVRAM_APPLE: {"boot-args": "-v"}}}, "Kernel": {"Quirks": {}}}
        text = guide_text(report(), bare)   # no NVIDIA boot-args: the recipe lines carry them instead
        self.assertEqual(text.count("Above 4G Decoding -> On"), 1)
        self.assertEqual(text.count("Resizable BAR / Re-Size BAR -> On"), 1)
        self.assertIn("do not flash a modified BIOS", text)

    def test_mt7922_7922_gets_the_experimental_opt_in_warning(self):
        text = guide_text(report(wifi_id="14C3-7922"))
        self.assertIn("14C3-7922, the ID the experimental Wi-Fi driver matches", text)
        self.assertIn("Include experimental drivers", text)
        self.assertIn("keep Ethernet plugged in", text)

    def test_rz616_0616_gets_the_experimental_opt_in_warning(self):
        text = guide_text(report(wifi_id="14C3-0616"))
        self.assertIn("14C3-0616 (RZ616", text)
        self.assertIn("AirportMtkWlan matches that ID on macOS 15.2+", text)
        self.assertIn("keep Ethernet plugged in", text)

    def test_separate_disk_backup_and_the_amd_16_core_check(self):
        text = guide_text(report())
        self.assertIn("has not been confirmed booting macOS yet", text)
        self.assertIn("put macOS on its own separate disk", text)
        self.assertIn("Back up the whole Windows disk", text)
        self.assertIn("cpuid_cores_per_package patch in this EFI must carry 16", text)
        self.assertIn("ProvideCurrentCpuInfo on", text)

    def test_another_machine_gets_none_of_it(self):
        text = guide_text(report(board="ASUSTEK ROG STRIX G713PV_G713PV"))
        self.assertNotIn("R9000P 2024", text)
        self.assertNotIn("Display mode / GPU Working Mode", text)


class CorpusAndDriverTables(unittest.TestCase):
    def test_the_corpus_holds_this_board_and_cpu_with_only_the_discrete_gpu(self):
        with gzip.open(os.path.join(REPO, "tests", "corpus", "machines.json.gz"), "rt") as fh:
            machines = json.load(fh)["machines"]
        rows = [m["hardware"] for m in machines
                if (m["hardware"].get("Motherboard") or {}).get("Name") == BOARD
                and "7945HX" in (m["hardware"].get("CPU") or {}).get("Processor Name", "")]
        self.assertGreaterEqual(len(rows), 20)
        for h in rows:
            self.assertEqual(h["CPU"]["Core Count"], "16")
            self.assertTrue(all(g.get("Device Type") == "Discrete GPU" for g in h.get("GPU") or []), h.get("GPU"))
        gpu_ids = {g["Device ID"] for h in rows for g in h.get("GPU") or []}
        self.assertEqual(gpu_ids, {"10DE-28E0", "10DE-2860"})   # RTX 4060 and 4070 Laptop, nothing else

    def test_both_rtx_ids_are_in_the_nvidia_driver_table(self):
        with open(os.path.join(REPO, "p1401", "nvidia_gsp_ids.json")) as fh:
            ids = json.load(fh)["ids"]
        self.assertIn("4060", ids["28E0"])
        self.assertIn("4070", ids["2860"])

    def test_mt7922_driver_gates_match_what_the_guide_says(self):
        # AirportMtkWlan 2.4.7 matches both IDs on macOS 15.2+ and 26, experimental opt-in
        self.assertTrue({"14C3-7922", "14C3-0616"} <= set(netsupport.MEDIATEK_WIFI_KEXT_IDS))
        row = next(d for d in community.DRIVERS if d["name"] == "AirportMtkWlan")
        self.assertTrue(row["experimental"])
        self.assertTrue({"14C3-7922", "14C3-0616"} <= set(row["ids"]))
        self.assertEqual(set(row["builds"]), {community.SEQUOIA, community.TAHOE})
        self.assertIn("SimpleMtkWlan", row["conflicts"])


if __name__ == "__main__":
    unittest.main()
