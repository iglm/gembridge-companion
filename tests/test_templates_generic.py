"""Generic templates instantiate and carry no domain vocabulary."""
from __future__ import annotations

import unittest

from gembridge_companion.mission_queue import MissionStatus
from gembridge_companion.mission_queue.templates_generic import get_generic_templates, list_templates

# Guard list: vocabulary from any single application domain must not leak
# into the generic registry.
DOMAIN_WORDS = ("checkout-page", "streaming-platform", "fertilizer",
                "field-plot", "course-platform")


class GenericTemplatesTests(unittest.TestCase):
    def test_registry_contents(self):
        self.assertEqual(list_templates(), sorted([
            "apply-after-verification", "cold-review", "content-batch",
            "csv-audit", "fix-bug", "migration", "onboarding",
            "quota-handover", "refactor-with-tests", "release-check",
            "research-with-sources", "review-pr", "verify-others-work"]))

    def test_no_domain_vocabulary(self):
        for tpl in get_generic_templates().values():
            blob = (tpl.title + tpl.objective_template
                    + " ".join(tpl.verification_checks)).lower()
            for word in DOMAIN_WORDS:
                self.assertNotIn(word, blob, f"{tpl.template_id}: {word}")

    def test_instantiate_renders_params(self):
        tpl = get_generic_templates()["fix-bug"]
        item = tpl.instantiate(mission_id="M1", batch_id="B1",
                               parameters={"bug_ref": "#42", "area": "auth"},
                               status=MissionStatus.LISTA)
        self.assertIn("#42", item.objective)
        with self.assertRaises(ValueError):
            tpl.instantiate(mission_id="M2", batch_id="B1", parameters={})


if __name__ == "__main__":
    unittest.main()
