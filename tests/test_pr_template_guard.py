"""Guard: the pull-request template keeps the house iron rules.

The template is a fixed form on purpose. If a future edit drops the
evidence, distinct-verification, error-first, no-secrets, privacy, or
fork-versus-companion sections, this test fails in CI instead of the
rules quietly disappearing.
"""

import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / ".github" / "pull_request_template.md"


class PullRequestTemplateGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = TEMPLATE.read_text(encoding="utf-8")
        cls.lower = cls.text.lower()

    def test_template_exists_and_is_substantial(self):
        self.assertGreater(len(self.text), 800)

    def test_evidence_and_no_invented_results(self):
        self.assertIn("no proof, no \"done\"", self.lower)
        self.assertIn("unverified", self.lower)
        self.assertIn("never invent", self.lower)

    def test_distinct_verification(self):
        self.assertIn("distinct reviewer", self.lower)
        self.assertIn("does not approve it", self.lower)

    def test_errors_first_and_no_repeat_of_corrected_mistakes(self):
        self.assertIn("errors and corrections", self.lower)
        self.assertIn("state errors first", self.lower)
        self.assertIn("guard against repeating", self.lower)

    def test_no_secrets_and_privacy_boundary(self):
        self.assertIn("no secrets anywhere", self.lower)
        self.assertIn("synthetic", self.lower)
        self.assertIn("docs/privacy-boundary.md", self.lower)

    def test_fork_versus_companion_scope(self):
        self.assertIn("clean fork", self.lower)
        self.assertIn("daily-use companion", self.lower)

    def test_plain_natural_communication_and_maintainer_merge(self):
        self.assertIn("plain, natural language", self.lower)
        self.assertIn("merging is the maintainer's decision", self.lower)


if __name__ == "__main__":
    unittest.main()
