import unittest, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fursa import countries as C

class T(unittest.TestCase):
    def test_remote_worldwide(self): self.assertEqual(C.eligibility(location="Worldwide", remote=True)[0], ["*"])
    def test_remote_anywhere_text(self): self.assertEqual(C.eligibility(location="Anywhere in the World", remote=True)[0], ["*"])
    def test_remote_us_only(self): self.assertEqual(C.eligibility(location="US Only", remote=True)[0], ["US"])
    def test_remote_unmappable_is_not_global(self): self.assertEqual(C.eligibility(location="Brazil", remote=True)[0], [])
    def test_remote_emea_includes_egypt(self): self.assertIn("EG", C.eligibility(location="EMEA", remote=True)[0])
    def test_onsite_city(self): self.assertEqual(C.eligibility(location="Berlin")[0], ["DE"])
    def test_onsite_unsupported_country_not_global(self): self.assertEqual(C.eligibility(location="Madrid, Spain")[0], [])
    def test_us_word_is_not_country(self): self.assertEqual(C.detect_countries("join us for a hackathon"), set())
    def test_us_uppercase(self): self.assertEqual(C.detect_countries("Remote, US"), {"US"})
    def test_nyc(self): self.assertIn("US", C.detect_countries("SF; NYC"))
    def test_call_open_to_all(self): self.assertEqual(C.eligibility(text="Open to all nationalities", kind="call")[0], ["*"])
    def test_call_developing(self):
        e = C.eligibility(text="for students from developing countries to study in Germany", kind="call")[0]
        self.assertIn("EG", e); self.assertNotIn("DE", e)   # host country is not eligibility
    def test_call_egyptian(self): self.assertEqual(C.eligibility(text="Open to Egyptian citizens, study in UK", kind="call")[0], ["EG"])
    def test_call_africa_region(self): self.assertIn("EG", C.eligibility(text="Applications from African youth", kind="call")[0])
    def test_call_host_only_uses_source_default(self):
        e = C.eligibility(text="scholarship at LSE in United Kingdom", kind="call", source_regions=C.AFRICA)[0]
        self.assertEqual(set(e), C.AFRICA)
    def test_call_unknown(self): self.assertEqual(C.eligibility(text="A grant for founders", kind="call")[0], [])
    def test_egypt_groups(self): self.assertTrue({"EG"} <= C.AFRICA and {"EG"} <= C.ARAB and "EG" in C.DEVELOPING)
    def test_eligible_for(self):
        self.assertTrue(C.eligible_for({"eligible": ["*"]}, "EG")); self.assertFalse(C.eligible_for({"eligible": ["US"]}, "EG")); self.assertFalse(C.eligible_for({"eligible": []}, "EG"))
    def test_sub_saharan_excludes_egypt(self):
        e = C.eligibility(text="DAAD scholarships 2027 for Sub-Saharan Africa", kind="call")[0]
        self.assertNotIn("EG", e); self.assertNotIn("MA", e); self.assertIn("NG", e)
    def test_africa_still_includes_egypt(self): self.assertIn("EG", C.eligibility(text="Open to Africa", kind="call")[0])
if __name__ == "__main__": unittest.main()
