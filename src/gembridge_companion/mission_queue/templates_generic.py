"""Generic developer mission templates (core, domain-free).

This registry is the generic set: refactor, review, bugfix, migration,
onboarding, release. Each template instantiates through MissionTemplate, so the
6-state machine and producer!=verifier rule apply unchanged.
"""
from __future__ import annotations

from typing import Dict, List

from . import MissionTemplate

VERSION = "1"


def get_generic_templates() -> Dict[str, MissionTemplate]:
    return {
        "refactor-with-tests": MissionTemplate(
            template_id=f"tpl-refactor-with-tests-v{VERSION}",
            title="Refactor {{module}} with regression tests",
            objective_template=(
                "Map dependencies of '{{module}}', add regression tests, "
                "refactor in small steps, keep coverage >= {{coverage_pct}}%."),
            required_params=["module", "coverage_pct"],
            verification_checks=[
                "Regression tests existed before the refactor",
                "Full suite green after, coverage target met or waived in writing",
                "Diff reviewed by someone other than the producer"],
            default_owner="developer"),
        "review-pr": MissionTemplate(
            template_id=f"tpl-review-pr-v{VERSION}",
            title="Review PR {{pr_ref}}",
            objective_template=(
                "Review '{{pr_ref}}' for correctness, tests, security "
                "boundaries and docs; report findings by severity."),
            required_params=["pr_ref"],
            verification_checks=[
                "Every finding cites file and line",
                "No finding invented without reading the diff",
                "Approve/request-changes decision stated explicitly"],
            default_owner="reviewer"),
        "fix-bug": MissionTemplate(
            template_id=f"tpl-fix-bug-v{VERSION}",
            title="Fix bug {{bug_ref}}",
            objective_template=(
                "Reproduce '{{bug_ref}}' with a failing test, fix the root "
                "cause in '{{area}}', prove the test passes."),
            required_params=["bug_ref", "area"],
            verification_checks=[
                "Failing reproduction test recorded before the fix",
                "Root cause stated, not just symptom patched",
                "Regression suite green"],
            default_owner="developer"),
        "migration": MissionTemplate(
            template_id=f"tpl-migration-v{VERSION}",
            title="Migrate {{subject}} from {{source}} to {{target}}",
            objective_template=(
                "Plan and execute migration of '{{subject}}' from "
                "'{{source}}' to '{{target}}' with a tested rollback."),
            required_params=["subject", "source", "target"],
            verification_checks=[
                "Rollback rehearsed on a copy before production",
                "Data integrity checks before/after match",
                "Cutover window and owner named"],
            default_owner="developer"),
        "onboarding": MissionTemplate(
            template_id=f"tpl-onboarding-v{VERSION}",
            title="Onboard to {{project}}",
            objective_template=(
                "Map '{{project}}' architecture, run it locally, document "
                "the three riskiest areas and open questions."),
            required_params=["project"],
            verification_checks=[
                "Local run reproduced from documented steps only",
                "Architecture map cites real modules",
                "Open questions listed, not guessed"],
            default_owner="developer"),
        "release-check": MissionTemplate(
            template_id=f"tpl-release-check-v{VERSION}",
            title="Release check {{version}}",
            objective_template=(
                "Verify release '{{version}}': changelog, version bump, "
                "CI green, artifact built from a clean tree."),
            required_params=["version"],
            verification_checks=[
                "Changelog entry matches shipped changes",
                "CI green on the exact release commit",
                "Rollback/revert path stated"],
            default_owner="maintainer"),
        "verify-others-work": MissionTemplate(
            template_id=f"tpl-verify-others-work-v{VERSION}",
            title="Verify {{subject}} (read-only)",
            objective_template="Cold-review '{{subject}}' from {{source}} without editing it; verdict with structured findings.",
            required_params=["subject", "source"],
            verification_checks=["Producer and verifier differ", "Findings cite location/expected/found/correction", "Report saved in workspace"],
            default_owner="verifier"),
        "research-with-sources": MissionTemplate(
            template_id=f"tpl-research-with-sources-v{VERSION}",
            title="Research {{question}}",
            objective_template="Answer '{{question}}' only from preserved sources; every numeric claim carries value, unit, base, condition and source or is marked unverified.",
            required_params=["question"],
            verification_checks=["Claims CSV validates", "Verified claims have preserved sources", "Unverified items carry blocker codes"],
            default_owner="researcher"),
        "csv-audit": MissionTemplate(
            template_id=f"tpl-csv-audit-v{VERSION}",
            title="Audit CSV {{path}}",
            objective_template="Profile and schema-validate '{{path}}'; report corrupt rows, null semantics and duplicate claim ids.",
            required_params=["path"],
            verification_checks=["Schema validator output attached", "Nulls declared with blocker codes"],
            default_owner="auditor"),
        "content-batch": MissionTemplate(
            template_id=f"tpl-content-batch-v{VERSION}",
            title="Content batch from {{source}}",
            objective_template="Produce the declared content batch from '{{source}}' with claims CSV and full workspace report; publish nothing.",
            required_params=["source"],
            verification_checks=["Deliverables exist in workspace", "Claims validate", "No publication performed"],
            default_owner="producer"),
        "quota-handover": MissionTemplate(
            template_id=f"tpl-quota-handover-v{VERSION}",
            title="Handover {{subject}}",
            objective_template="Package state, evidence hashes, blockers and next step for '{{subject}}' so another agent resumes without the chat.",
            required_params=["subject"],
            verification_checks=["Handover report in workspace", "Evidence hashes match", "Next step is executable"],
            default_owner="producer"),
        "cold-review": MissionTemplate(
            template_id=f"tpl-cold-review-v{VERSION}",
            title="Cold review {{subject}}",
            objective_template="Review '{{subject}}' with no prior conversation context through numbers, logic and completeness lenses.",
            required_params=["subject"],
            verification_checks=["Reviewer had no producer context", "Graduated verdict stated"],
            default_owner="verifier"),
        "apply-after-verification": MissionTemplate(
            template_id=f"tpl-apply-after-verification-v{VERSION}",
            title="Apply verified {{subject}}",
            objective_template="Apply '{{subject}}' only after its verification dependency is done by a different verifier.",
            required_params=["subject"],
            verification_checks=["Dependency done before start", "Rollback path stated"],
            default_owner="producer"),
    }


def list_templates() -> List[str]:
    return sorted(get_generic_templates())
