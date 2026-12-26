#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import rdd


SAMPLE = """# Example

```text
# Requirement
This heading is inside a fence and should be ignored.
```

## Root goal
Keep development loops traceable.

## Need
Reviewers need to recover why each loop exists.

## Requirement
Extract explicit trace sections.

## Requirement validity
Validity scope: Loop-local.
Revisit signal status: Not observed.

## Rationale
Reduce token cost.

## Failure prevented
Avoid inventing missing requirements.

## Spec
- Parse ATX headings.

## Tests
- Ignore fenced headings.

## Non-goals
- Do not write source files.
"""

HIERARCHY_SAMPLE = """# Requirements

## Requirement Hierarchy

### R0: Reduce attention

- Status: confirmed
- Requirement: Reduce operator attention for asset management.
- Rationale: Avoid repeated manual account checks.
- Failure prevented: Building unrelated provider experiments.
- Assumptions: Read-only analysis comes first.
- Revisit when: Full automation is considered.

### R1: Keep analysis read-only

- Status: confirmed
- Requirement: Analysis commands must not submit orders.
- Rationale: Reports should be safe to run repeatedly.
- Failure prevented: Read-only reports causing live side effects.
"""

KOREAN_HIERARCHY_SAMPLE = """# 요구사항 계층 문서

## R0: 토큰 낭비를 줄이는 안전한 스케줄링

상태: 활성
요구사항: 실행 가능한 작업이 있을 때만 Codex를 호출한다.
근거: 반복 polling에서 불필요한 토큰 사용을 줄여야 한다.
방지 실패: 대기 작업이 없는데도 Codex를 호출하는 상태.
파생 규칙: pause, cooldown, dependency gate를 먼저 평가한다.
재검토 시점: 실행 모델이 바뀔 때.

## R1: 리뷰 전 적용 금지

요구사항: 완료된 작업은 리뷰 전 source-of-truth에 반영하지 않는다.
근거: worker 결과와 운영자 승인 상태를 분리해야 한다.
방지 실패: 검토되지 않은 변경이 완료로 취급되는 상태.
"""

RETROACTIVE_REVIEW_SAMPLE = """# Retroactive Review

## Root Goal

- Goal: Adopt RDD without rewriting existing project history.
  Rationale: The project already has specs and tests but incomplete requirement trace.

## Retroactive Coverage

- What appears already traceable: review/apply safety behavior.
- What is inferred but not confirmed: long-term automation direction.
- Specs/tests without recovered rationale: legacy retry behavior.

## Candidate Requirements

- R1: Keep review state trustworthy
  Requirement: Accept/apply output must agree with persisted task state.
  Rationale: Operators decide whether to retry or clean up from this output.
  Failure prevented: A successful mutation appearing as a lock failure.
  Decision class: Durable Requirement.
  Derived specs/tests: idempotent already-applied accept returns success.
  Revisit when: accept/apply state transitions are redesigned.

## Decision Register

- D1: Limit US live beta orders
  Decision class: Temporary Experiment Policy.
  Durability: Temporary.
  Acceptance scope: beta-only policy accepted.
  Policy horizon: Next manual review.
  Promotion rule: Promote only if repeated across markets or providers.
  Expiration rule: Expires after the beta run or superseding review.
  Canonical owner: Operations lead.

## Automation Boundary

- Automate now: read-only review bundle generation.
- Require human review: source-of-truth requirement adoption.
- Do not automate yet: broad policy changes.

## Non-goals

- Do not rewrite historical task logs.
"""


def semantic_entry(key: str, title: str, parent: str, *, previous: str | None = None) -> str:
    previous_line = f"- Previous identifiers: {previous}\n" if previous else ""
    return (
        f"## {key}: {title}\n\n"
        f"- Parent: {parent}\n"
        "- Decision class: Durable Requirement\n"
        "- Validity scope: Durable\n"
        f"- Requirement: {title}.\n"
        f"- Rationale: {title} matters.\n"
        f"- Failure prevented: Losing {title.lower()}.\n"
        "- Assumptions: The project still needs this requirement.\n"
        "- Derived specs: Current contracts preserve this requirement.\n"
        "- Revisit when: The project boundary changes.\n"
        f"{previous_line}"
    )


def semantic_requirements(*children: str, root_key: str = "ROOT-REQ-TRACEABLE-LOOPS") -> str:
    return "# Requirements\n\n" + semantic_entry(
        root_key,
        "Keep loops traceable",
        "none",
        previous="R0",
    ) + "\n" + "\n".join(children)


def valid_loop(reference: str = "REQ-READ-ONLY") -> str:
    return f"""# Read-only loop

Requirement reference: {reference}
Loop unit: one pull request

## Spec

## Tests / Checks

## Implementation

## Review

## Non-goals
"""


class RddToolTest(unittest.TestCase):
    def test_trace_extracts_expected_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.md"
            path.write_text(SAMPLE, encoding="utf-8")
            trace = rdd.build_trace(path)

        self.assertEqual(trace["schema_version"], "rdd.trace.v1")
        self.assertEqual(
            trace["fields"]["need"][0]["text"],
            "Reviewers need to recover why each loop exists.",
        )
        self.assertIn("requirement", trace["fields"])
        self.assertEqual(
            trace["fields"]["revisit_signal_status"][0]["text"],
            "Not observed.",
        )
        self.assertEqual(trace["fields"]["requirement"][0]["text"], "Extract explicit trace sections.")
        self.assertNotIn("This heading is inside a fence", json.dumps(trace, ensure_ascii=False))

    def test_gaps_reports_missing_required_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.md"
            path.write_text("# Requirement\n\nOnly one field.\n", encoding="utf-8")
            trace = rdd.build_trace(path)

        gap_fields = {gap["field"] for gap in trace["gaps"]}
        self.assertIn("rationale", gap_fields)
        self.assertIn("failure_prevented", gap_fields)
        self.assertIn("validity_scope", gap_fields)
        self.assertIn("automation_boundary", gap_fields)

    def test_durable_requirement_requires_validity_conditions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "durable.md"
            path.write_text(
                "# Requirement validity\n\nValidity scope: Durable.\n",
                encoding="utf-8",
            )
            trace = rdd.build_trace(path)

        gap_fields = {gap["field"] for gap in trace["gaps"]}
        self.assertIn("assumptions", gap_fields)
        self.assertIn("revisit_when", gap_fields)

    def test_temporary_requirement_requires_expiration_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "temporary.md"
            path.write_text(
                "# Requirement validity\n\nValidity scope: Temporary/scoped.\n",
                encoding="utf-8",
            )
            trace = rdd.build_trace(path)

        gap_fields = {gap["field"] for gap in trace["gaps"]}
        self.assertIn("expiration_rule", gap_fields)

    def test_validity_conditions_satisfy_conditional_gaps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            durable = root / "durable.md"
            durable.write_text(
                "# Requirement validity\n\n"
                "Validity scope: Durable requirement.\n"
                "Assumptions: The operating boundary remains reliable.\n"
                "Revisit when: The operating boundary changes.\n",
                encoding="utf-8",
            )
            temporary = root / "temporary.md"
            temporary.write_text(
                "# Requirement validity\n\n"
                "Validity scope: Temporary/scoped policy.\n"
                "Expiration rule: The experiment ends.\n",
                encoding="utf-8",
            )

            durable_trace = rdd.build_trace(durable)
            temporary_trace = rdd.build_trace(temporary)

        durable_gaps = {gap["field"] for gap in durable_trace["gaps"]}
        temporary_gaps = {gap["field"] for gap in temporary_trace["gaps"]}
        self.assertNotIn("assumptions", durable_gaps)
        self.assertNotIn("revisit_when", durable_gaps)
        self.assertNotIn("expiration_rule", temporary_gaps)

    def test_directory_scan_skips_private_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            public = root / "public.md"
            private_dir = root / ".private"
            private_dir.mkdir()
            private_file = private_dir / "private.md"
            public.write_text("# Requirement\n\nPublic.\n", encoding="utf-8")
            private_file.write_text("# Requirement\n\nPrivate.\n", encoding="utf-8")

            trace = rdd.build_trace(root)

        texts = [item["text"] for item in trace["fields"]["requirement"]]
        self.assertEqual(texts, ["Public."])

    def test_numbered_heading_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.md"
            path.write_text("### 1. Requirement\n\nNumbered heading.\n", encoding="utf-8")
            trace = rdd.build_trace(path)

        self.assertEqual(trace["fields"]["requirement"][0]["text"], "Numbered heading.")

    def test_rdd_hierarchy_bullet_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requirements.md"
            path.write_text(HIERARCHY_SAMPLE, encoding="utf-8")
            trace = rdd.build_trace(path)

        self.assertEqual(trace["fields"]["root_goal"][0]["heading"], "R0: Reduce attention")
        self.assertEqual(
            trace["fields"]["root_goal"][0]["text"],
            "Reduce operator attention for asset management.",
        )
        self.assertEqual(len(trace["fields"]["requirement"]), 2)
        self.assertIn("rationale", trace["fields"])
        self.assertIn("failure_prevented", trace["fields"])
        self.assertEqual(trace["fields"]["assumptions"][0]["text"], "Read-only analysis comes first.")
        self.assertNotIn("spec", trace["fields"])

    def test_numeric_hierarchy_accepts_period_separator(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requirements.md"
            path.write_text(
                HIERARCHY_SAMPLE.replace("R0:", "R0.").replace("R1:", "R1."),
                encoding="utf-8",
            )
            trace = rdd.build_trace(path)
            issues, _aliases = rdd.validate_requirement_hierarchy(
                rdd.parse_requirement_entries(path)
            )

        self.assertEqual(trace["fields"]["root_goal"][0]["heading"], "R0. Reduce attention")
        self.assertEqual(len(trace["fields"]["requirement"]), 2)
        self.assertEqual(issues, [])

    def test_semantic_hierarchy_extracts_root_and_child_requirements(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requirements.md"
            path.write_text(
                semantic_requirements(
                    semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-TRACEABLE-LOOPS")
                ),
                encoding="utf-8",
            )
            trace = rdd.build_trace(path)

        headings = [item["heading"] for item in trace["fields"]["requirement"]]
        self.assertIn("ROOT-REQ-TRACEABLE-LOOPS: Keep loops traceable", headings)
        self.assertIn("REQ-READ-ONLY: Keep analysis read-only", headings)
        self.assertEqual(trace["schema_version"], "rdd.trace.v1")

    def test_semantic_heading_title_is_requirement_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requirements.md"
            path.write_text(
                "## ROOT-REQ-TRACEABLE-LOOPS: Keep loops traceable\n\n"
                "## REQ-READ-ONLY: Keep analysis read-only\n",
                encoding="utf-8",
            )
            trace = rdd.build_trace(path)

        texts = [item["text"] for item in trace["fields"]["requirement"]]
        self.assertIn("Keep loops traceable", texts)
        self.assertIn("Keep analysis read-only", texts)

    def test_semantic_hierarchy_requires_exactly_one_root(self):
        child = semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-MISSING")
        missing_root_issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries("# Requirements\n\n" + child)
        )
        duplicate_root_issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries(
                semantic_requirements()
                + "\n"
                + semantic_entry("ROOT-REQ-SECOND-GOAL", "Keep another root", "none")
            )
        )

        self.assertIn("semantic_root_count", {issue.code for issue in missing_root_issues})
        self.assertIn("semantic_root_count", {issue.code for issue in duplicate_root_issues})

    def test_semantic_hierarchy_rejects_duplicate_key(self):
        duplicate = semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-TRACEABLE-LOOPS")
        issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries(semantic_requirements(duplicate, duplicate))
        )

        self.assertIn("duplicate_key", {issue.code for issue in issues})

    def test_numeric_hierarchy_remains_valid_without_semantic_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            requirements = root / "requirements.md"
            loops = root / "loops"
            loops.mkdir()
            requirements.write_text(HIERARCHY_SAMPLE, encoding="utf-8")
            (loops / "legacy-loop.md").write_text(valid_loop("R1"), encoding="utf-8")

            issues, _active = rdd.validate_structure([requirements], loops, [])

        self.assertEqual(issues, [])

    def test_validation_rejects_invalid_or_mixed_primary_identifiers(self):
        invalid = semantic_entry("REQ-lowercase", "Use an invalid key", "ROOT-REQ-TRACEABLE-LOOPS")
        invalid_issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries(semantic_requirements(invalid))
        )
        mixed_issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries(semantic_requirements() + "\n" + HIERARCHY_SAMPLE)
        )

        self.assertIn("invalid_requirement_identifier", {issue.code for issue in invalid_issues})
        self.assertIn("mixed_hierarchy", {issue.code for issue in mixed_issues})

    def test_semantic_hierarchy_rejects_missing_parent_and_cycle(self):
        missing_parent = semantic_entry("REQ-MISSING-PARENT", "Require a parent", "REQ-NOT-DEFINED")
        missing_issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries(semantic_requirements(missing_parent))
        )
        cycle_issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries(
                semantic_requirements(
                    semantic_entry("REQ-CYCLE-A", "Cycle A", "REQ-CYCLE-B"),
                    semantic_entry("REQ-CYCLE-B", "Cycle B", "REQ-CYCLE-A"),
                )
            )
        )

        self.assertIn("missing_parent", {issue.code for issue in missing_issues})
        self.assertIn("hierarchy_cycle", {issue.code for issue in cycle_issues})

    def test_semantic_hierarchy_requires_durable_fields(self):
        incomplete = """## REQ-INCOMPLETE: Incomplete requirement

- Parent: ROOT-REQ-TRACEABLE-LOOPS
- Requirement: Stay incomplete.
"""
        issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries(semantic_requirements(incomplete))
        )

        missing_messages = [issue.message for issue in issues if issue.code == "missing_required_field"]
        self.assertTrue(any("Rationale" in message for message in missing_messages))
        self.assertTrue(any("Revisit When" in message for message in missing_messages))

    def test_semantic_root_requires_root_parent_and_durable_decision_class(self):
        invalid_root = semantic_entry(
            "ROOT-REQ-TRACEABLE-LOOPS",
            "Keep loops traceable",
            "REQ-OTHER",
        ).replace("Decision class: Durable Requirement", "Decision class: Implementation Choice")
        issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries("# Requirements\n\n" + invalid_root)
        )

        codes = {issue.code for issue in issues}
        self.assertIn("invalid_root_parent", codes)
        self.assertIn("invalid_root_decision_class", codes)

    def test_previous_identifier_is_not_a_current_loop_reference(self):
        child = semantic_entry(
            "REQ-READ-ONLY",
            "Keep analysis read-only",
            "ROOT-REQ-TRACEABLE-LOOPS",
            previous="R1",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            requirements = root / "requirements.md"
            loops = root / "loops"
            loops.mkdir()
            requirements.write_text(semantic_requirements(child), encoding="utf-8")
            (loops / "read-only-loop.md").write_text(valid_loop("R1"), encoding="utf-8")

            issues, _active = rdd.validate_structure([requirements], loops, [])

        self.assertIn("undefined_requirement_reference", {issue.code for issue in issues})

    def test_previous_identifier_is_not_a_current_parent_reference(self):
        child = semantic_entry(
            "REQ-CHILD",
            "Keep the child requirement",
            "R1",
        )
        parent = semantic_entry(
            "REQ-PRIMARY-PARENT",
            "Keep the primary parent",
            "ROOT-REQ-TRACEABLE-LOOPS",
            previous="R1",
        )
        issues, _aliases = rdd.validate_requirement_hierarchy(
            self._entries(semantic_requirements(parent, child))
        )

        self.assertIn("missing_parent", {issue.code for issue in issues})

    def test_loop_validation_rejects_undefined_reference_filename_and_metadata(self):
        child = semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-TRACEABLE-LOOPS")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            requirements = root / "requirements.md"
            loops = root / "loops"
            loops.mkdir()
            requirements.write_text(semantic_requirements(child), encoding="utf-8")
            (loops / "Bad_Name.md").write_text("# Invalid\n\nRequirement reference: REQ-UNKNOWN\n", encoding="utf-8")

            issues, _active = rdd.validate_structure(
                [requirements],
                loops,
                [],
                r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$",
            )

        codes = {issue.code for issue in issues}
        self.assertIn("invalid_loop_filename", codes)
        self.assertIn("undefined_requirement_reference", codes)
        self.assertIn("missing_loop_metadata", codes)
        self.assertIn("missing_loop_section", codes)

    def test_validate_allows_active_loop_and_ready_rejects_it(self):
        child = semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-TRACEABLE-LOOPS")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            requirements = root / "requirements.md"
            loops = root / "loops"
            loops.mkdir()
            requirements.write_text(semantic_requirements(child), encoding="utf-8")
            (loops / "read-only-loop.md").write_text(valid_loop(), encoding="utf-8")

            validate_code, validate_output = self._run_main(["validate", str(requirements), "--loops", str(loops)])
            ready_code, ready_output = self._run_main(["ready", str(requirements), "--loops", str(loops)])

        self.assertEqual(validate_code, 0)
        self.assertIn("No structural contract violations", validate_output)
        self.assertEqual(ready_code, 1)
        self.assertIn("active_loop_remaining", ready_output)

    def test_validate_can_check_hierarchy_without_loop_policy(self):
        child = semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-TRACEABLE-LOOPS")
        with tempfile.TemporaryDirectory() as tmp:
            requirements = Path(tmp) / "requirements.md"
            requirements.write_text(semantic_requirements(child), encoding="utf-8")

            code, output = self._run_main(["validate", str(requirements)])

        self.assertEqual(code, 0)
        self.assertIn("Active loop validation: not requested", output)

    def test_validate_combines_multiple_requirement_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            requirements = root / "REQUIREMENTS.md"
            details = root / "requirements"
            details.mkdir()
            requirements.write_text(semantic_requirements(), encoding="utf-8")
            (details / "read-only.md").write_text(
                semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-TRACEABLE-LOOPS"),
                encoding="utf-8",
            )

            issues, _active = rdd.validate_structure([requirements, details], None, [])

        self.assertEqual(issues, [])

    def test_loop_filename_pattern_is_project_selected(self):
        child = semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-TRACEABLE-LOOPS")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            requirements = root / "requirements.md"
            loops = root / "loops"
            loops.mkdir()
            requirements.write_text(semantic_requirements(child), encoding="utf-8")
            (loops / "Team_123.md").write_text(valid_loop(), encoding="utf-8")

            default_issues, _active = rdd.validate_structure([requirements], loops, [])
            strict_issues, _active = rdd.validate_structure(
                [requirements],
                loops,
                [],
                r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$",
            )

        self.assertNotIn("invalid_loop_filename", {issue.code for issue in default_issues})
        self.assertIn("invalid_loop_filename", {issue.code for issue in strict_issues})

    def test_ready_succeeds_without_active_loop(self):
        child = semantic_entry("REQ-READ-ONLY", "Keep analysis read-only", "ROOT-REQ-TRACEABLE-LOOPS")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            requirements = root / "requirements.md"
            loops = root / "loops"
            loops.mkdir()
            requirements.write_text(semantic_requirements(child), encoding="utf-8")
            (loops / "README.md").write_text("# Support\n", encoding="utf-8")
            (loops / ".notes.md").write_text("# Support\n", encoding="utf-8")

            ready_code, ready_output = self._run_main(["ready", str(requirements), "--loops", str(loops)])

        self.assertEqual(ready_code, 0)
        self.assertIn("Active loop documents: 0", ready_output)

    def test_guard_io_failure_uses_exit_code_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.md"
            loops = Path(tmp) / "loops"
            loops.mkdir()
            code, output = self._run_main(["validate", str(missing), "--loops", str(loops)])

        self.assertEqual(code, 2)
        self.assertIn("No such requirement source", output)

    def test_guard_unexpected_failure_uses_exit_code_two(self):
        with mock.patch.object(rdd, "validate_structure", side_effect=RuntimeError("unexpected guard failure")):
            code, output = self._run_main(["validate", "requirements.md"])

        self.assertEqual(code, 2)
        self.assertIn("unexpected guard failure", output)

    def test_invalid_loop_options_use_exit_code_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            requirements = Path(tmp) / "requirements.md"
            requirements.write_text(HIERARCHY_SAMPLE, encoding="utf-8")
            missing_loops_code, missing_loops_output = self._run_main(
                ["validate", str(requirements), "--loop-name-pattern", "["]
            )
            invalid_pattern_code, invalid_pattern_output = self._run_main(
                ["validate", str(requirements), "--loops", str(Path(tmp)), "--loop-name-pattern", "["]
            )

        self.assertEqual(missing_loops_code, 2)
        self.assertIn("require --loops", missing_loops_output)
        self.assertEqual(invalid_pattern_code, 2)
        self.assertIn("unterminated character set", invalid_pattern_output)

    def test_onboarding_templates_satisfy_structural_validation(self):
        project_root = Path(__file__).resolve().parents[2]
        requirements = project_root / "templates" / "requirements.md"
        loop_template = project_root / "templates" / "active_loop.md"
        with tempfile.TemporaryDirectory() as tmp:
            loops = Path(tmp) / "loops"
            loops.mkdir()
            (loops / "first-capability.md").write_text(
                loop_template.read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            issues, _active = rdd.validate_structure([requirements], loops, [])

        self.assertEqual(issues, [])

    def test_existing_cli_commands_remain_successful(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.md"
            path.write_text(SAMPLE, encoding="utf-8")
            results = {
                command: self._run_main([command, str(path)])[0]
                for command in ("trace", "prompt", "gaps")
            }

        self.assertEqual(results, {"trace": 0, "prompt": 0, "gaps": 0})

    def test_korean_plain_hierarchy_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requirements.ko.md"
            path.write_text(KOREAN_HIERARCHY_SAMPLE, encoding="utf-8")
            trace = rdd.build_trace(path)

        self.assertEqual(
            trace["fields"]["root_goal"][0]["text"],
            "실행 가능한 작업이 있을 때만 Codex를 호출한다.",
        )
        self.assertEqual(len(trace["fields"]["requirement"]), 2)
        self.assertEqual(
            trace["fields"]["rationale"][0]["text"],
            "반복 polling에서 불필요한 토큰 사용을 줄여야 한다.",
        )
        self.assertEqual(
            trace["fields"]["failure_prevented"][0]["text"],
            "대기 작업이 없는데도 Codex를 호출하는 상태.",
        )
        self.assertEqual(trace["fields"]["spec"][0]["text"], "pause, cooldown, dependency gate를 먼저 평가한다.")
        self.assertEqual(trace["fields"]["revisit_when"][0]["text"], "실행 모델이 바뀔 때.")

    def test_retroactive_review_output_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "retroactive.md"
            path.write_text(RETROACTIVE_REVIEW_SAMPLE, encoding="utf-8")
            trace = rdd.build_trace(path)

        root_goals = [item["text"] for item in trace["fields"]["root_goal"]]
        requirements = [item["text"] for item in trace["fields"]["requirement"]]
        rationales = [item["text"] for item in trace["fields"]["rationale"]]
        failures = [item["text"] for item in trace["fields"]["failure_prevented"]]
        specs = [item["text"] for item in trace["fields"]["spec"]]
        review_focus = [item["text"] for item in trace["fields"]["review_focus"]]
        automation = [item["text"] for item in trace["fields"]["automation_boundary"]]
        decision_classes = [item["text"] for item in trace["fields"]["decision_class"]]
        acceptance_scopes = [item["text"] for item in trace["fields"]["acceptance_scope"]]
        promotion_rules = [item["text"] for item in trace["fields"]["promotion_rule"]]

        self.assertIn("Adopt RDD without rewriting existing project history.", root_goals)
        self.assertIn("Accept/apply output must agree with persisted task state.", requirements)
        self.assertIn("Operators decide whether to retry or clean up from this output.", rationales)
        self.assertIn("A successful mutation appearing as a lock failure.", failures)
        self.assertIn("idempotent already-applied accept returns success.", specs)
        self.assertIn("Temporary Experiment Policy.", decision_classes)
        self.assertIn("beta-only policy accepted.", acceptance_scopes)
        self.assertIn("Promote only if repeated across markets or providers.", promotion_rules)
        self.assertTrue(any("review/apply safety behavior." in text for text in review_focus))
        self.assertTrue(any("read-only review bundle generation." in text for text in automation))
        self.assertEqual(trace["fields"]["non_goals"][0]["text"], "- Do not rewrite historical task logs.")

    def test_existing_project_with_trace_gaps_recommends_retroactive_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            (docs / "SPEC.md").write_text(
                "# Spec\n\nThe current CLI lists sessions.\n",
                encoding="utf-8",
            )
            (docs / "ROADMAP.md").write_text(
                "# Roadmap\n\n- Add notifications later.\n",
                encoding="utf-8",
            )

            trace = rdd.build_trace(root)
            rendered = rdd.render_gaps_markdown(trace)

        self.assertEqual(trace["recommendations"][0]["kind"], "retroactive_review_recommended")
        self.assertEqual(trace["recommendations"][0]["guide"], "docs/07-retroactive-rdd-review.md")
        self.assertIn("read-only retroactive RDD coverage review", rendered)
        self.assertIn("docs/07-retroactive-rdd-review.md", rendered)

    def test_file_scan_does_not_recommend_retroactive_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "SPEC.md"
            path.write_text("# Spec\n\nOne file.\n", encoding="utf-8")
            trace = rdd.build_trace(path)

        self.assertEqual(trace["recommendations"], [])

    def _entries(self, text: str) -> list[rdd.RequirementEntry]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requirements.md"
            path.write_text(text, encoding="utf-8")
            return rdd.parse_requirement_entries(path)

    def _run_main(self, argv: list[str]) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = rdd.main(argv)
        return code, output.getvalue()


def requirement_doc(*entries: tuple[str, str]) -> str:
    return "# Requirements\n\n" + "".join(f"## {key}: Title\n\n- Requirement: {text}\n\n" for key, text in entries)


BASE_ENTRIES = (("R0", "Outcome holds."), ("R1", "Orders stay cancellable."))

TRACE_FIELDS = {
    "Goal": "Customers keep control of orders.",
    "Requirement reference": "R1",
    "Scope": "Cancellation module.",
    "Non-goals": "Refunds.",
    "Spec": "Cancel is allowed before shipping.",
    "Acceptance evidence": "Cancellation tests run in CI.",
    "Requirement changes": "none",
    "Behavior": "unchanged",
    "Test changes": "none",
}


def trace_body(**overrides: str | None) -> str:
    fields = dict(TRACE_FIELDS)
    for name, value in overrides.items():
        label = {
            "reference": "Requirement reference",
            "non_goals": "Non-goals",
            "evidence": "Acceptance evidence",
            "changes": "Requirement changes",
            "tests": "Test changes",
            "decision": "Requirement decision",
            "statement": "Requirement",
        }.get(name, name.capitalize())
        if value is None:
            fields.pop(label, None)
        else:
            fields[label] = value
    return "Intro.\n\n## RDD trace\n\n" + "".join(f"- {key}: {value}\n" for key, value in fields.items())


class CheckPrTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("docs/req.md", requirement_doc(*BASE_ENTRIES))
        self.write("src/app.py", "value = 1\n")
        self.write("tests/test_app.py", "assert True\n")
        self.base = self.commit()

    def git(self, *args: str) -> str:
        command = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        command += ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, name: str, text: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def run_cli(self, body: str, *extra: str, sources: tuple[str, ...] = ("docs",), base: str | None = None):
        trace = self.root / "trace.md"
        trace.write_text(body, encoding="utf-8")
        argv = ["check-pr", "--repo", str(self.repo), "--base", base or self.base, "--head", "HEAD"]
        argv += ["--trace", str(trace), "--json", *extra]
        for source in sources:
            argv += ["--requirements", source]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = rdd.main(argv)
        return code, json.loads(out.getvalue())

    def codes(self, result: dict) -> set[tuple[str, str]]:
        return {(item["code"], item["identifier"] or item["field"]) for item in result["findings"]}

    def test_unchanged_refactor_is_ready(self) -> None:
        self.write("src/app.py", "VALUE = 1\n")
        head = self.commit()
        code, result = self.run_cli(trace_body(), "--tests", "tests")
        self.assertEqual((code, result["status"], result["findings"]), (0, "ready", []))
        self.assertEqual((result["base"], result["head"], result["merge_base"]), (self.base, head, self.base))
        self.assertEqual(result["references"], ["R1"])

    def test_behavior_change_needs_requirement_decision(self) -> None:
        code, result = self.run_cli(trace_body(behavior="changed"))
        self.assertEqual(code, 1)
        self.assertEqual(self.codes(result), {("missing_field", "decision")})
        code, _result = self.run_cli(trace_body(behavior="changed", decision="R1 still covers it."))
        self.assertEqual(code, 0)

    def test_additions_changes_and_removals_must_be_declared(self) -> None:
        self.write("docs/req.md", requirement_doc(("R0", "Outcome holds."), ("R2", "Audit every cancel.")))
        self.write("docs/more.md", "## R3: New\n\n- Requirement: Notify.\n")
        self.commit()
        code, result = self.run_cli(trace_body(reference="R2", decision="Re-scoped."))
        self.assertEqual(code, 1)
        self.assertEqual(result["requirement_changes"], {"added": ["R2", "R3"], "changed": [], "removed": ["R1"]})
        self.assertEqual({key for code_, key in self.codes(result)}, {"R1", "R2", "R3"})

        body = trace_body(reference="R1, R2", changes="added R2, R3; removed R1", decision="Re-scoped.")
        self.assertEqual(self.run_cli(body)[0], 0)

    def test_text_change_is_detected_and_false_declaration_rejected(self) -> None:
        self.write("docs/req.md", requirement_doc(("R0", "Outcome holds."), ("R1", "Orders cancel within a day.")))
        self.commit()
        code, result = self.run_cli(trace_body(changes="changed R0", decision="Narrowed."))
        self.assertEqual(code, 1)
        self.assertEqual(
            self.codes(result), {("undeclared_requirement_change", "R1"), ("unmatched_requirement_change", "R0")}
        )
        self.assertEqual(self.run_cli(trace_body(changes="changed R1", decision="Narrowed."))[0], 0)

    def test_moving_an_entry_and_nested_children_do_not_mark_others_changed(self) -> None:
        nested = "## R0: Root\n\n- Requirement: Outcome.\n\n### R1: Child\n\n- Requirement: {}\n"
        self.write("docs/req.md", nested.format("Old."))
        base = self.commit()
        self.write("docs/req.md", nested.format("New."))
        self.commit()
        _code, result = self.run_cli(trace_body(), base=base)
        self.assertEqual(result["requirement_changes"]["changed"], ["R1"])

        self.git("mv", "docs/req.md", "docs/moved.md")
        moved_base = self.git("rev-parse", "HEAD")
        self.commit()
        _code, result = self.run_cli(trace_body(), base=moved_base)
        self.assertEqual(result["requirement_changes"], {"added": [], "changed": [], "removed": []})

    def test_base_branch_progress_is_not_attributed_to_the_pr(self) -> None:
        self.git("checkout", "-q", "-b", "topic")
        self.write("src/app.py", "value = 2\n")
        self.commit()
        self.git("checkout", "-q", "main")
        self.write("docs/req.md", requirement_doc(*BASE_ENTRIES, ("R2", "Added on main.")))
        advanced = self.commit()
        self.git("checkout", "-q", "topic")
        code, result = self.run_cli(trace_body(), base=advanced)
        self.assertEqual((code, result["base"], result["merge_base"]), (0, advanced, self.base))

    def test_missing_refs_duplicates_and_ambiguity(self) -> None:
        _code, result = self.run_cli(trace_body(reference="R9"))
        self.assertEqual(self.codes(result), {("undefined_requirement_reference", "R9")})
        _code, result = self.run_cli(trace_body(reference="R1, R1"))
        self.assertEqual(self.codes(result), {("ambiguous_requirement_reference", "R1")})
        _code, result = self.run_cli(trace_body(reference="R1 and friends"))
        self.assertEqual(self.codes(result), {("invalid_requirement_reference", "reference")})
        _code, result = self.run_cli(trace_body(changes="updated R1"))
        self.assertEqual(self.codes(result), {("invalid_change_declaration", "requirement_changes")})
        _code, result = self.run_cli(trace_body() + "- Spec: Another one.\n")
        self.assertEqual(self.codes(result), {("duplicate_field", "spec")})
        _code, result = self.run_cli(trace_body() + "\n## RDD trace\n")
        self.assertEqual(self.codes(result), {("ambiguous_trace", "")})

        self.write("docs/dup.md", "## R1: Again\n\n- Requirement: Other.\n")
        self.commit()
        code, result = self.run_cli(trace_body(changes="changed R1", decision="x y."))
        self.assertEqual(code, 1)
        self.assertIn(("duplicate_identifier", "R1"), self.codes(result))

    def test_semantic_hierarchy_and_migrated_identifier(self) -> None:
        self.write(
            "docs/req.md",
            "## ROOT-REQ-ORDERS: Root\n\n- Requirement: Outcome.\n\n"
            "## REQ-CANCEL: Cancel\n\n- Requirement: Cancellable.\n- Previous identifiers: R1\n",
        )
        self.commit()
        changes = "added ROOT-REQ-ORDERS, REQ-CANCEL; removed R0, R1"
        body = trace_body(reference="[REQ-CANCEL](docs/req.md)", changes=changes, decision="Migrated.")
        code, result = self.run_cli(body)
        self.assertEqual((code, result["findings"]), (0, []))
        _code, result = self.run_cli(trace_body(reference="R9", changes=changes, decision="Migrated."))
        self.assertEqual(self.codes(result), {("undefined_requirement_reference", "R9")})

    def test_empty_and_placeholder_values_are_not_ready(self) -> None:
        for value in ("", "TODO", "tbd", "`TODO`", "...", "<describe>", "[fill in]", "N/A", "none", "TODO: later"):
            with self.subTest(value=value):
                code, result = self.run_cli(trace_body(spec=value))
                self.assertEqual(code, 1)
                self.assertEqual({field for _code, field in self.codes(result)}, {"spec"})
        for value in ("unknown until staging", "pending", "not run", "\n  - [ ] run tests", "\n  - [x]"):
            with self.subTest(evidence=value):
                self.assertEqual(self.run_cli(trace_body(evidence=value))[0], 1)
        for value in ("<https://example.com/run/1>", "\n  - [x] unit tests in CI", "The `TODO` marker is rejected."):
            with self.subTest(evidence=value):
                self.assertEqual(self.run_cli(trace_body(evidence=value))[0], 0)
        self.assertEqual(self.run_cli(trace_body(non_goals="none"))[0], 0)

    def test_hidden_fenced_and_unindented_text_does_not_fill_fields(self) -> None:
        self.assertEqual(self.run_cli(trace_body(spec="<!-- explain -->"))[0], 1)
        self.assertEqual(self.run_cli(trace_body(spec=None) + "```\n- Spec: hidden\n```\n")[0], 1)
        self.assertEqual(self.run_cli(trace_body(spec=None) + "- Spec:\n\nUnrelated closing remark.\n")[0], 1)
        _code, result = self.run_cli("No trace here.\n")
        self.assertEqual(self.codes(result), {("missing_trace", "")})

    def test_shipped_template_is_not_ready_unfilled(self) -> None:
        template = Path(__file__).resolve().parents[2] / "templates" / "rdd_trace.md"
        code, result = self.run_cli(template.read_text(encoding="utf-8"))
        self.assertEqual(code, 1)
        self.assertEqual({field for _code, field in self.codes(result)}, set(rdd.PR_ALWAYS_REQUIRED))

    def test_loop_local_needs_statement_and_no_hierarchy(self) -> None:
        code, result = self.run_cli(trace_body(reference="loop-local"), sources=())
        self.assertEqual((code, self.codes(result)), (1, {("missing_field", "statement")}))
        body = trace_body(reference="loop-local", statement="Rename stays internal.")
        code, result = self.run_cli(body, sources=())
        self.assertEqual((code, result["loop_local"]), (0, True))

    def test_test_changes_must_be_declared_when_paths_are_given(self) -> None:
        self.write("tests/test_app.py", "assert 1\n")
        self.commit()
        _code, result = self.run_cli(trace_body(), "--tests", "tests")
        self.assertEqual(self.codes(result), {("undeclared_test_change", "test_changes")})
        self.assertEqual(result["changed_test_files"], ["tests/test_app.py"])
        self.assertEqual(self.run_cli(trace_body(tests="Updated assertion."), "--tests", "tests")[0], 0)
        self.assertEqual(self.run_cli(trace_body())[0], 0)

    def test_unmatched_test_declaration_only_warns(self) -> None:
        code, result = self.run_cli(trace_body(tests="Added a case."), "--tests", "tests")
        self.assertEqual((code, result["status"], result["findings"][0]["severity"]), (0, "ready", "warning"))

    def test_warn_mode_reports_without_failing(self) -> None:
        code, result = self.run_cli(trace_body(evidence="TODO"), "--warn")
        self.assertEqual((code, result["mode"], result["status"]), (0, "warn", "not_ready"))

    def test_evidence_stays_out_of_output_and_worktree_is_untouched(self) -> None:
        self.write("docs/req.md", requirement_doc(("R0", "Uncommitted edit.")))
        code, result = self.run_cli(trace_body(evidence="private-evidence-marker"), "--warn")
        self.assertEqual((code, result["status"]), (0, "ready"))
        self.assertNotIn("private-evidence-marker", json.dumps(result))
        self.assertEqual(self.git("status", "--porcelain"), "M docs/req.md")

    def test_invocation_failures_exit_two_even_in_warn_mode(self) -> None:
        for extra, kwargs in (
            ((), {"base": "no-such-ref"}),
            ((), {"sources": ("typo.md",)}),
            ((), {"sources": ("../outside",)}),
            (("--tests", "typo"), {}),
        ):
            with self.subTest(extra=extra, kwargs=kwargs):
                code, result = self.run_cli(trace_body(), "--warn", *extra, **kwargs)
                self.assertEqual((code, result["status"]), (2, "error"))


if __name__ == "__main__":
    unittest.main()
