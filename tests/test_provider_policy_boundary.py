"""Provider policy boundary: the guard travels with every dispatch."""
from __future__ import annotations

import unittest

from gembridge_companion.delegate_tools import build_delegation
from gembridge_companion.p1_tools import quota_calendar


class ProviderPolicyBoundaryTests(unittest.TestCase):
    def test_dispatch_prompt_carries_authorized_access_guard(self):
        out = build_delegation(
            mission_id="P1", batch_id="policy", title="T",
            objective="Review the module.", worker="api-worker",
            verifier="verifier-1",
            acceptance_checks=["unittest suite green"])
        prompt = out["dispatch_prompt"]
        self.assertIn("no automating or scraping a consumer web UI",
                      prompt)
        self.assertIn("no rotating accounts or keys to dodge limits",
                      prompt)
        self.assertIn("never switch identity to keep going", prompt)

    def test_quota_rule_rejects_identity_rotation(self):
        out = quota_calendar([{"name": "project-a",
                               "remaining_tokens": 1000}])
        self.assertIn("never identities rotated to circumvent",
                      out["rule"])


if __name__ == "__main__":
    unittest.main()
