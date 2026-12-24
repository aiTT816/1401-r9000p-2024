"""NullEthernet comes from the maintained fork's pinned release, not the dead Bitbucket download (#236).

Upstream pointed NullEthernet at bitbucket.org, which returns HTTP 410, so a build for a PC with no supported
network adapter stopped at that download. Loading the engine repoints the entry at stevezz3/OS-X-Null-Ethernet
1.0.9, pinned by SHA-256, under a licence entry that lets the mirror host it with its source."""
import unittest

from p1401 import engine, licenses


class NullEthernetSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine._load_engine()
        from Scripts.datasets import kext_data
        cls.kext = kext_data.kexts[kext_data.kext_index_by_name["NullEthernet"]]

    def test_no_bitbucket_url_is_left(self):
        self.assertNotIn("bitbucket.org", self.kext.download_info["url"])
        self.assertEqual(self.kext.github_repo, {"owner": "stevezz3", "repo": "OS-X-Null-Ethernet"})

    def test_the_download_is_pinned_by_hash(self):
        self.assertEqual(self.kext.download_info, engine.NULL_ETHERNET)
        self.assertRegex(self.kext.download_info["sha256"], r"\A[0-9a-f]{64}\Z")
        self.assertTrue(self.kext.download_info["url"].endswith("/NullEthernet-1.0.9-RELEASE.zip"))

    def test_the_mirror_may_host_it_with_its_source(self):
        ok, reason, source = licenses.hostable(self.kext.download_info["url"])
        self.assertTrue(ok, reason)
        self.assertEqual(source, "https://github.com/stevezz3/OS-X-Null-Ethernet/archive/refs/tags/1.0.9.tar.gz")


if __name__ == "__main__":
    unittest.main()
