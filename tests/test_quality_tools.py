import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gembridge_companion.quality_tools import (claim_ledger_audit,
                                              csv_schema_validate,
                                              privacy_guard)
from gembridge_companion.server import TOOLS, Companion


import tempfile
import unittest


class ConvertedTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._td.name)
    def tearDown(self):
        self._td.cleanup()

    def test_privacy_guard_detects_without_echoing(self):
        tmp_path = self.tmp_path
        (tmp_path / "a.md").write_text("token sk-TESTDUMMY1234567890ABCDEF here\n")
        (tmp_path / "b.md").write_text("Cita APA limpia (Autor, 2024).\n")
        out = privacy_guard([tmp_path])
        assert out["clean"] is False
        assert out["findings"][0]["rule"] == "openai-style-key"
        assert "TESTDUMMY" not in str(out)


    def test_csv_schema_verified_without_source_and_corrupt_row(self):
        tmp_path = self.tmp_path
        p = tmp_path / "claims.csv"
        p.write_text("afirmacion,valor,estado,fuente\n"
                     "dosis,120,verificada,libro.md\n"
                     "otra,50,verificada,\n"
                     "rota,10,por verificar,,extra\n")
        out = csv_schema_validate(p, ["afirmacion", "valor", "estado", "fuente"],
                                  ["valor"], "estado", "fuente")
        assert out["valid"] is False
        errs = {(e["row"], e["error"]) for e in out["errors"]}
        assert (3, "verified_without_source") in errs
        assert (4, "extra_fields_unquoted_commas") in errs


    def test_claim_audit_untracked(self):
        tmp_path = self.tmp_path
        (tmp_path / "g.md").write_text("Aplicar 120 kg/ha y luego 35 % de pérdida.\n")
        (tmp_path / "l.csv").write_text("valor,estado\n120,verificada\n")
        out = claim_ledger_audit(tmp_path / "g.md", tmp_path / "l.csv")
        assert out["pass"] is False and len(out["untracked"]) == 1
        assert out["untracked"][0]["match"].startswith("35")


    def test_tools_registered(self):
        tmp_path = self.tmp_path
        names = {t["name"] for t in TOOLS}
        assert {"workflow_privacy_guard", "workflow_csv_schema_validate",
                "workflow_claim_ledger_audit"} <= names
        assert len(TOOLS) == 43
        c = Companion(state_dir=tmp_path / "s", workspace=tmp_path)
        (tmp_path / "x.md").write_text("limpio\n")
        assert c.workflow_privacy_guard({"paths": ["."]})["clean"] is True

if __name__ == "__main__":
    unittest.main()
