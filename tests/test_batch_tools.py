import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gembridge_companion.batch_tools import (claims_validate, evidence_pack,
                                             prompt_render)
from gembridge_companion.server import TOOLS, Companion

HEADER = "afirmacion,valor,unidad,base,condicion,fuente_en_workspace,estado,observacion\n"


import tempfile
import unittest


class ConvertedTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._td.name)
    def tearDown(self):
        self._td.cleanup()

    def test_claims_validate_counts_and_corrupt_row(self):
        tmp_path = self.tmp_path
        p = tmp_path / "datos-afirmaciones.csv"
        p.write_text(HEADER
                     + "Cafe vivero AF,100,mL/10 L,agua,drench,cap.md,verificada,ok\n"
                     + "Dosis sin fuente,50,mL/L,planta,drench,,[por verificar],falta\n"
                     + "Rota,10,kg/ha,suelo,lluvia,cap.md,verificada,extra,sin-comillas\n")
        out = claims_validate(p)
        assert out["valid"] is False
        assert out["verified"] == 1 and out["unverified"] == 1
        assert any(e["error"] == "extra_fields_unquoted_commas" for e in out["errors"])


    def test_claims_validate_numeric_missing_fields(self):
        tmp_path = self.tmp_path
        p = tmp_path / "c.csv"
        p.write_text(HEADER + "Dosis,120,,,,cap.md,verificada,\n")
        out = claims_validate(p)
        missing = {e["column"] for e in out["errors"]
                   if e["error"] == "numeric_claim_missing_field"}
        assert missing == {"unidad", "base", "condicion"}


    def test_evidence_pack_hashes_and_status(self):
        tmp_path = self.tmp_path
        (tmp_path / "guion.md").write_text("uno dos tres\n")
        (tmp_path / "resultado.json").write_text(json.dumps(
            {"mission_id": "M-1", "status": "in-verification"}))
        out = evidence_pack([tmp_path / "guion.md", tmp_path / "resultado.json",
                             tmp_path / "falta.md"], "M-1")
        assert out["ready_for_verification"] is False
        assert out["issues"][0]["error"] == "missing_file"
        assert out["files"][0]["sha256"] == hashlib.sha256(b"uno dos tres\n").hexdigest()
        assert out["files"][0]["words"] == 3
        ok = evidence_pack([tmp_path / "resultado.json"], "M-1")
        assert ok["ready_for_verification"] is True


    def test_prompt_render_uses_live_tool_names(self):
        tmp_path = self.tmp_path
        names = [t["name"] for t in TOOLS]
        out = prompt_render(names, "libros/x/cap.md", "Libro", "Cap", "Muse 8",
                            "mision-tanda4", "Lucas Mateo Tabares Franco")
        assert "workflow__workflow_claims_validate" in out["prompt"]
        assert "workflow__workflow_evidence_pack" in out["prompt"]
        assert "Muse 8" in out["prompt"] and "in-verification" in out["prompt"]
        assert len(TOOLS) == 43
        c = Companion(state_dir=tmp_path / "s", workspace=tmp_path)
        rendered = c.workflow_prompt_render({"chapter_path": "libros/x/cap.md"})
        assert rendered["tool_names"][0].startswith("workflow__workflow_")

if __name__ == "__main__":
    unittest.main()
