import ssl, unittest
from p1401 import tls
class TlsTest(unittest.TestCase):
    def test_verification_stays_on_without_strict_profile(self):
        ctx=tls.context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        strict=getattr(ssl,'VERIFY_X509_STRICT',0)
        if strict: self.assertFalse(ctx.verify_flags & strict)
if __name__=='__main__': unittest.main()
