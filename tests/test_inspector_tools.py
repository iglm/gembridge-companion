import tempfile, unittest
from pathlib import Path
from gembridge_companion.inspector_tools import (
    decimal_locale_guard, doi_syntax_check, link_integrity_check)
from gembridge_companion.server import TOOLS

class InspectorTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
    def write(self, name, text):
        p = self.dir / name; p.write_text(text, encoding="utf-8"); return p
    def test_plain_domain_flagged_clickable_ok(self):
        p = self.write("a.md", "Ver lucasmateo.cloud y [web](https://lucasmateo.cloud/) y https://doi.org/10.5281/zenodo.123")
        r = link_integrity_check([p])
        self.assertFalse(r["valid"])
        self.assertEqual(r["issues"][0]["error"], "plain_text_domain_not_clickable")
    def test_broken_relative(self):
        p = self.write("a.md", "[x](no-existe.md)")
        self.assertEqual(link_integrity_check([p])["issues"][0]["error"], "broken_relative_link")
    def test_doi(self):
        p = self.write("a.md", "DOI 10.5281/zenodo.24884937 y doi.org/malo")
        r = doi_syntax_check([p])
        self.assertEqual(r["count"], 1); self.assertFalse(r["valid"])
    def test_decimal_mixed(self):
        p = self.write("a.md", "Dosis 1,5 kg y 2.5 L")
        self.assertFalse(decimal_locale_guard([p])["valid"])
        p2 = self.write("b.md", "Dosis 1,5 kg y 2,5 L")
        self.assertTrue(decimal_locale_guard([p2])["valid"])
    def test_registry_26(self):
        names = [t["name"] for t in TOOLS]
        self.assertEqual(len(names), 26)
        for n in ("workflow_link_integrity_check", "workflow_doi_syntax_check",
                  "workflow_decimal_locale_guard"):
            self.assertIn(n, names)

if __name__ == "__main__":
    unittest.main()
