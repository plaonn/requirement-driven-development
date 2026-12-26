#!/usr/bin/env python3
"""Small read-only RDD trace helper.

This tool extracts explicit Requirement Driven Development sections from
Markdown files. It does not infer missing requirements or update source files.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, asdict
from pathlib import Path, PurePosixPath
from textwrap import shorten


SCHEMA_VERSION = "rdd.trace.v1"

FIELD_LABELS = {
    "root_goal": "Root goal",
    "need": "Need",
    "requirement": "Requirement",
    "validity_scope": "Requirement validity",
    "rationale": "Rationale",
    "failure_prevented": "Failure prevented",
    "assumptions": "Assumptions",
    "revisit_when": "Revisit when",
    "revisit_signal_status": "Revisit signal status",
    "spec": "Spec",
    "checks": "Tests / Checks",
    "implementation": "Implementation",
    "non_goals": "Non-goals",
    "automation_boundary": "Automation boundary",
    "decision_class": "Decision class",
    "durability": "Durability",
    "acceptance_scope": "Acceptance scope",
    "policy_horizon": "Policy horizon",
    "promotion_rule": "Promotion rule",
    "expiration_rule": "Expiration rule",
    "canonical_owner": "Canonical owner",
    "boundary_clarification": "Boundary clarification",
    "review_focus": "Review focus",
    "requirement_changes": "Requirement changes discovered",
    "revalidation_outcome": "Revalidation outcome",
    "affected_traces": "Affected traces",
}

SECTION_ALIASES = {
    "root goal": "root_goal",
    "root goals": "root_goal",
    "근본 목표": "root_goal",
    "상위 목표": "root_goal",
    "목표": "root_goal",
    "goal": "root_goal",
    "goals": "root_goal",
    "need": "need",
    "needs": "need",
    "stakeholder need": "need",
    "stakeholder needs": "need",
    "need context": "need",
    "need / goal context": "need",
    "need goal context": "need",
    "stakeholder 필요": "need",
    "need 맥락": "need",
    "필요 맥락": "need",
    "requirement": "requirement",
    "candidate requirement": "requirement",
    "candidate requirements": "requirement",
    "요구사항": "requirement",
    "복원된 requirement": "requirement",
    "requirement validity": "validity_scope",
    "validity scope": "validity_scope",
    "validity": "validity_scope",
    "유효성 범위": "validity_scope",
    "requirement 유효성": "validity_scope",
    "rationale": "rationale",
    "why this matters": "rationale",
    "why this exists": "rationale",
    "근거": "rationale",
    "이유": "rationale",
    "필요성": "rationale",
    "failure prevented": "failure_prevented",
    "failures prevented": "failure_prevented",
    "risk prevented": "failure_prevented",
    "risk": "failure_prevented",
    "risks": "failure_prevented",
    "방지 실패": "failure_prevented",
    "예방하는 실패": "failure_prevented",
    "실패 방지": "failure_prevented",
    "실패 예방": "failure_prevented",
    "방지하는 위험": "failure_prevented",
    "위험": "failure_prevented",
    "spec": "spec",
    "specs": "spec",
    "specification": "spec",
    "acceptance criteria": "spec",
    "derived spec": "spec",
    "derived specs": "spec",
    "derived specs tests": "spec",
    "derived specs/tests": "spec",
    "spec trace": "spec",
    "명세": "spec",
    "규칙": "spec",
    "인수 기준": "spec",
    "파생 규칙": "spec",
    "파생 명세": "spec",
    "파생 specs tests": "spec",
    "tests": "checks",
    "test": "checks",
    "checks": "checks",
    "tests checks": "checks",
    "tests / checks": "checks",
    "tests/checks": "checks",
    "테스트": "checks",
    "검사": "checks",
    "테스트 검사": "checks",
    "implementation": "implementation",
    "implementation notes": "implementation",
    "implementation note": "implementation",
    "what changed": "implementation",
    "implementation choices": "implementation",
    "구현": "implementation",
    "구현 메모": "implementation",
    "변경 내용": "implementation",
    "구현 선택": "implementation",
    "구현 선택지": "implementation",
    "non goals": "non_goals",
    "non-goals": "non_goals",
    "non goal": "non_goals",
    "non-goal": "non_goals",
    "out of scope": "non_goals",
    "비목표": "non_goals",
    "범위 밖": "non_goals",
    "제외 항목": "non_goals",
    "automation boundary": "automation_boundary",
    "automate now": "automation_boundary",
    "require human review": "automation_boundary",
    "require review": "automation_boundary",
    "do not automate yet": "automation_boundary",
    "자동화 경계": "automation_boundary",
    "지금 자동화": "automation_boundary",
    "사람 리뷰 필요": "automation_boundary",
    "리뷰 필요": "automation_boundary",
    "아직 자동화하지 않음": "automation_boundary",
    "decision class": "decision_class",
    "decision classification": "decision_class",
    "decision register": "decision_class",
    "durability": "durability",
    "acceptance scope": "acceptance_scope",
    "accepted scope": "acceptance_scope",
    "policy horizon": "policy_horizon",
    "promotion rule": "promotion_rule",
    "expiration rule": "expiration_rule",
    "canonical owner": "canonical_owner",
    "결정 분류": "decision_class",
    "분류": "decision_class",
    "지속성": "durability",
    "수용 범위": "acceptance_scope",
    "승인 범위": "acceptance_scope",
    "정책 horizon": "policy_horizon",
    "정책 기간": "policy_horizon",
    "승격 규칙": "promotion_rule",
    "만료 규칙": "expiration_rule",
    "기준 owner": "canonical_owner",
    "소유자": "canonical_owner",
    "boundary clarification": "boundary_clarification",
    "boundary clarification questions": "boundary_clarification",
    "boundary questions first": "boundary_clarification",
    "open questions": "boundary_clarification",
    "unresolved requirement candidates": "boundary_clarification",
    "question needed": "boundary_clarification",
    "adoption boundary": "boundary_clarification",
    "경계 확인": "boundary_clarification",
    "경계 명확화": "boundary_clarification",
    "경계 확인 질문": "boundary_clarification",
    "열린 질문": "boundary_clarification",
    "미해결 requirement 후보": "boundary_clarification",
    "미해결 요구사항 후보": "boundary_clarification",
    "필요한 질문": "boundary_clarification",
    "승격 경계": "boundary_clarification",
    "review focus": "review_focus",
    "retroactive coverage": "review_focus",
    "change risk": "review_focus",
    "evidence": "review_focus",
    "known trace": "review_focus",
    "리뷰 초점": "review_focus",
    "소급 coverage": "review_focus",
    "소급 커버리지": "review_focus",
    "변경 위험": "review_focus",
    "근거 문서": "review_focus",
    "확인된 trace": "review_focus",
    "requirement changes discovered": "requirement_changes",
    "requirement change examples": "requirement_changes",
    "what would count as requirement change": "requirement_changes",
    "발견된 요구사항 변경": "requirement_changes",
    "요구사항 변경 예시": "requirement_changes",
    "follow ups": "requirement_changes",
    "follow-ups": "requirement_changes",
    "후속 작업": "requirement_changes",
    "revalidation outcome": "revalidation_outcome",
    "revalidation result": "revalidation_outcome",
    "disposition": "revalidation_outcome",
    "재검증 결과": "revalidation_outcome",
    "처분": "revalidation_outcome",
    "affected traces": "affected_traces",
    "affected trace": "affected_traces",
    "propagation": "affected_traces",
    "영향받는 trace": "affected_traces",
    "전파": "affected_traces",
    "assumption": "assumptions",
    "assumptions": "assumptions",
    "가정": "assumptions",
    "revisit": "revisit_when",
    "revisit when": "revisit_when",
    "재검토 조건": "revisit_when",
    "재검토 시점": "revisit_when",
    "다시 볼 때": "revisit_when",
    "revisit signal status": "revisit_signal_status",
    "revisit status": "revisit_signal_status",
    "재검토 신호 상태": "revisit_signal_status",
}

REQUIRED_FIELDS = (
    "root_goal",
    "requirement",
    "validity_scope",
    "rationale",
    "failure_prevented",
    "spec",
    "checks",
    "non_goals",
)

CONDITIONAL_FIELDS = (
    "automation_boundary",
)

CURRENT_TRUTH_FILENAMES = {
    "readme.md",
    "readme.ko.md",
    "spec.md",
    "roadmap.md",
    "tasks.md",
}

GAP_QUESTIONS = {
    "root_goal": "What larger user, product, business, technical, or operational goal does this loop serve?",
    "requirement": "What stable requirement defines this loop boundary?",
    "validity_scope": "Is this a loop-local requirement, durable requirement, or temporary/scoped policy?",
    "rationale": "Why does this requirement matter now?",
    "failure_prevented": "What bad outcome, regression, or scope failure does this requirement prevent?",
    "spec": "What rules, boundaries, contracts, or acceptance criteria express the requirement?",
    "checks": "What tests, builds, reviews, or manual checks protect the spec?",
    "non_goals": "What adjacent work is intentionally out of scope for this loop?",
    "automation_boundary": "If this loop automates state-changing work, what may run now, what needs human review, and what must not be automated yet?",
    "assumptions": "What conditions must remain true for this durable requirement to stay valid?",
    "revisit_when": "What observable signals should trigger revalidation of this durable requirement?",
    "expiration_rule": "What event or condition expires this temporary or scoped policy?",
}

SKIP_DIRS = {".git", ".hg", ".svn", ".mypy_cache", ".pytest_cache", "__pycache__", "node_modules"}

NUMERIC_REQUIREMENT_RE = re.compile(r"^R(\d+)$", re.IGNORECASE)
ROOT_REQUIREMENT_RE = re.compile(r"^ROOT-REQ-[A-Z0-9]+(?:-[A-Z0-9]+)*$")
CHILD_REQUIREMENT_RE = re.compile(r"^REQ-[A-Z0-9]+(?:-[A-Z0-9]+)*$")

SEMANTIC_REQUIRED_FIELDS = (
    "parent",
    "decision_class",
    "validity_scope",
    "requirement",
    "rationale",
    "failure_prevented",
    "assumptions",
    "derived_specs",
    "revisit_when",
)

LOOP_REQUIRED_HEADINGS = (
    "spec",
    "checks",
    "implementation",
    "review",
    "non_goals",
)


@dataclass
class Section:
    field: str
    file: str
    heading: str
    level: int
    text: str


@dataclass
class RequirementEntry:
    key: str
    title: str
    file: str
    line: int
    fields: dict[str, str]


@dataclass
class ValidationIssue:
    code: str
    file: str
    message: str


def normalize_heading(value: str) -> str:
    lowered = value.strip().lower()
    lowered = re.sub(r"^#+\s*", "", lowered)
    lowered = re.sub(r"\s+#*$", "", lowered)
    lowered = re.sub(r"^\d+[\.)]\s*", "", lowered)
    lowered = lowered.replace("_", " ")
    lowered = lowered.replace(":", " ")
    lowered = re.sub(r"[`*()[\]{}]", "", lowered)
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered.strip()


def heading_to_field(heading: str) -> str | None:
    normalized = normalize_heading(heading)
    if normalized in SECTION_ALIASES:
        return SECTION_ALIASES[normalized]
    return None


def is_fence(line: str) -> bool:
    stripped = line.lstrip()
    return stripped.startswith("```") or stripped.startswith("~~~")


def markdown_headings(lines: list[str]) -> list[tuple[int, int, str, str | None]]:
    headings: list[tuple[int, int, str, str | None]] = []
    in_fence = False

    for index, line in enumerate(lines):
        if is_fence(line):
            in_fence = not in_fence
            continue

        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if match and not in_fence:
            level = len(match.group(1))
            heading = match.group(2).strip()
            headings.append((index, level, heading, heading_to_field(heading)))
    return headings


def parse_markdown(path: Path, root: Path) -> list[Section]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    headings = markdown_headings(lines)
    sections: list[Section] = []

    for heading_index, (start, level, heading, field) in enumerate(headings):
        if not field:
            continue
        end = len(lines)
        for next_start, next_level, _next_heading, _next_field in headings[heading_index + 1 :]:
            if next_level <= level:
                end = next_start
                break
        body = "\n".join(lines[start + 1 : end]).strip()
        if body:
            sections.append(
                Section(
                    field=field,
                    file=str(path.relative_to(root)),
                    heading=heading,
                    level=level,
                    text=body,
                )
            )
    return sections


def parse_inline_field_lines(
    lines: list[str],
    *,
    allow_plain: bool,
    respect_fences: bool,
) -> list[tuple[int, str, str]]:
    parsed: list[tuple[int, str, str]] = []
    current_index: int | None = None
    in_fence = False

    prefix = r"(?:[-*]\s+)?"
    if allow_plain:
        pattern = re.compile(rf"^\s*{prefix}([^:\n]{{1,80}}):\s*(.*)$")
    else:
        pattern = re.compile(r"^\s*[-*]\s+([^:\n]{1,80}):\s*(.*)$")

    for line_number, line in enumerate(lines):
        if respect_fences and is_fence(line):
            in_fence = not in_fence
            current_index = None
            continue
        if in_fence:
            continue

        match = pattern.match(line)
        if match:
            field = heading_to_field(match.group(1))
            if field:
                parsed.append((line_number, field, match.group(2).strip()))
                current_index = len(parsed) - 1
                continue
            current_index = None
            continue

        if current_index is not None and (line.startswith("  ") or line.startswith("\t")):
            continuation = line.strip()
            if continuation:
                item_line, item_field, item_value = parsed[current_index]
                parsed[current_index] = (item_line, item_field, "\n".join(part for part in (item_value, continuation) if part))
            continue

        if line.strip():
            current_index = None

    return [(line_number, field, value) for line_number, field, value in parsed if value]


def parse_field_lines(lines: list[str], *, allow_plain: bool = True) -> dict[str, str]:
    fields: dict[str, list[str]] = {}
    for _line_number, field, value in parse_inline_field_lines(lines, allow_plain=allow_plain, respect_fences=True):
        fields.setdefault(field, []).append(value)

    return {field: "\n".join(parts).strip() for field, parts in fields.items() if parts}


def nearest_heading(headings: list[tuple[int, int, str, str | None]], line_number: int) -> tuple[int, str]:
    current_level = 0
    current_heading = "inline field"
    for heading_line, level, heading, _field in headings:
        if heading_line >= line_number:
            break
        current_level = level
        current_heading = heading
    return current_level, current_heading


def parse_inline_fields(path: Path, root: Path) -> list[Section]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    headings = markdown_headings(lines)
    sections: list[Section] = []

    for line_number, field, value in parse_inline_field_lines(lines, allow_plain=True, respect_fences=True):
        level, heading = nearest_heading(headings, line_number)
        sections.append(
            Section(
                field=field,
                file=str(path.relative_to(root)),
                heading=heading,
                level=level,
                text=value,
            )
        )
    return sections


def parse_rdd_hierarchy(path: Path, root: Path) -> list[Section]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    headings = markdown_headings(lines)
    sections: list[Section] = []

    for heading_index, (start, level, heading, _field) in enumerate(headings):
        match = re.match(r"^R(\d+)\s*[:.]\s*(.+)$", heading.strip(), re.IGNORECASE)
        if not match:
            continue

        requirement_number = int(match.group(1))
        title = match.group(2).strip()
        end = len(lines)
        for next_start, next_level, _next_heading, _next_field in headings[heading_index + 1 :]:
            if next_level <= level:
                end = next_start
                break

        bullet_fields = parse_field_lines(lines[start + 1 : end], allow_plain=True)
        heading_label = heading.strip()

        if requirement_number == 0:
            sections.append(
                Section(
                    field="root_goal",
                    file=str(path.relative_to(root)),
                    heading=heading_label,
                    level=level,
                    text=bullet_fields.get("requirement") or title,
                )
            )

        for field, value in bullet_fields.items():
            sections.append(
                Section(
                    field=field,
                    file=str(path.relative_to(root)),
                    heading=heading_label,
                    level=level,
                    text=value,
                )
            )

    return sections


def semantic_heading_parts(heading: str) -> tuple[str, str] | None:
    match = re.match(r"^(ROOT-REQ-[A-Z0-9]+(?:-[A-Z0-9]+)*|REQ-[A-Z0-9]+(?:-[A-Z0-9]+)*)\s*:\s*(.+)$", heading)
    if not match:
        return None
    return match.group(1), match.group(2).strip()


def parse_semantic_hierarchy(path: Path, root: Path) -> list[Section]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    headings = markdown_headings(lines)
    sections: list[Section] = []

    for heading_index, (start, level, heading, _field) in enumerate(headings):
        parts = semantic_heading_parts(heading.strip())
        if not parts:
            continue

        _key, title = parts
        end = len(lines)
        for next_start, next_level, _next_heading, _next_field in headings[heading_index + 1 :]:
            if next_level <= level:
                end = next_start
                break

        bullet_fields = parse_field_lines(lines[start + 1 : end], allow_plain=True)
        heading_label = heading.strip()
        requirement_text = bullet_fields.get("requirement") or title
        sections.append(
            Section(
                field="requirement",
                file=str(path.relative_to(root)),
                heading=heading_label,
                level=level,
                text=requirement_text,
            )
        )

        for field, value in bullet_fields.items():
            if field == "requirement":
                continue
            sections.append(
                Section(
                    field=field,
                    file=str(path.relative_to(root)),
                    heading=heading_label,
                    level=level,
                    text=value,
                )
            )

    return sections


def path_mentions_private(path: Path) -> bool:
    return ".private" in path.parts


def collect_markdown_paths(source: Path) -> list[Path]:
    source = source.resolve()
    allow_private = path_mentions_private(source)

    if source.is_file():
        return [source] if source.suffix.lower() == ".md" else []
    if not source.is_dir():
        raise FileNotFoundError(f"No such file or directory: {source}")

    paths: list[Path] = []
    for candidate in source.rglob("*.md"):
        parts = set(candidate.relative_to(source).parts)
        if not allow_private and ".private" in parts:
            continue
        if parts & SKIP_DIRS:
            continue
        paths.append(candidate)
    return sorted(paths)


def build_trace(source: Path) -> dict:
    root = source.resolve() if source.is_dir() else source.resolve().parent
    files = collect_markdown_paths(source)
    fields: dict[str, list[Section]] = {key: [] for key in FIELD_LABELS}
    for path in files:
        for section in parse_markdown(path, root):
            fields.setdefault(section.field, []).append(section)
        for section in parse_inline_fields(path, root):
            fields.setdefault(section.field, []).append(section)
        for section in parse_rdd_hierarchy(path, root):
            fields.setdefault(section.field, []).append(section)
        for section in parse_semantic_hierarchy(path, root):
            fields.setdefault(section.field, []).append(section)
    fields = dedupe_fields(fields)

    field_data = {
        key: [asdict(section) for section in sections]
        for key, sections in fields.items()
        if sections
    }
    gaps = gap_items(fields)
    recommendations = recommendation_items(source, files, fields)
    return {
        "schema_version": SCHEMA_VERSION,
        "source": str(source),
        "files": [str(path.relative_to(root)) for path in files],
        "fields": field_data,
        "gaps": gaps,
        "recommendations": recommendations,
        "boundary_questions": [gap["question"] for gap in gaps],
    }


def dedupe_fields(fields: dict[str, list[Section]]) -> dict[str, list[Section]]:
    deduped: dict[str, list[Section]] = {}
    for field, sections in fields.items():
        seen: set[tuple[str, str, str, str]] = set()
        for section in sections:
            key = (section.field, section.file, section.heading, section.text)
            if key in seen:
                continue
            seen.add(key)
            deduped.setdefault(field, []).append(section)
    return deduped


def gap_items(fields: dict[str, list[Section]]) -> list[dict[str, str]]:
    gaps: list[dict[str, str]] = []
    for field in REQUIRED_FIELDS:
        if not fields.get(field):
            gaps.append(
                {
                    "field": field,
                    "label": FIELD_LABELS[field],
                    "kind": "missing",
                    "question": GAP_QUESTIONS[field],
                }
            )
    for field in CONDITIONAL_FIELDS:
        if not fields.get(field):
            gaps.append(
                {
                    "field": field,
                    "label": FIELD_LABELS[field],
                    "kind": "conditional",
                    "question": GAP_QUESTIONS[field],
                }
            )

    validity_text = "\n".join(
        section.text.lower() for section in fields.get("validity_scope", [])
    )
    if "durable" in validity_text:
        for field in ("assumptions", "revisit_when"):
            if not fields.get(field):
                gaps.append(
                    {
                        "field": field,
                        "label": FIELD_LABELS[field],
                        "kind": "missing",
                        "question": GAP_QUESTIONS[field],
                    }
                )
    if any(term in validity_text for term in ("temporary", "scoped")):
        if not fields.get("expiration_rule"):
            gaps.append(
                {
                    "field": "expiration_rule",
                    "label": FIELD_LABELS["expiration_rule"],
                    "kind": "missing",
                    "question": GAP_QUESTIONS["expiration_rule"],
                }
            )
    return gaps


def has_current_truth_surface(files: list[Path]) -> bool:
    for path in files:
        lower_name = path.name.lower()
        lower_parts = [part.lower() for part in path.parts]
        if lower_name in CURRENT_TRUTH_FILENAMES:
            return True
        if "docs" in lower_parts and lower_name.endswith(".md"):
            return True
        if "tests" in lower_parts and lower_name.endswith(".md"):
            return True
    return False


def recommendation_items(source: Path, files: list[Path], fields: dict[str, list[Section]]) -> list[dict[str, str]]:
    if not source.is_dir():
        return []
    if not files or not has_current_truth_surface(files):
        return []

    missing_core_trace = any(
        not fields.get(field)
        for field in ("root_goal", "requirement", "rationale", "failure_prevented")
    )
    if not missing_core_trace:
        return []

    return [
        {
            "kind": "retroactive_review_recommended",
            "guide": "docs/07-retroactive-rdd-review.md",
            "message": (
                "This directory has current-truth surfaces but incomplete requirement trace. "
                "Start with a read-only retroactive RDD coverage review before promoting "
                "recovered candidates into source-of-truth docs or implementation work."
            ),
        }
    ]


def normalize_contract_label(value: str) -> str:
    lowered = value.strip().lower()
    lowered = re.sub(r"[^a-z0-9가-힣]+", "_", lowered)
    return lowered.strip("_")


CONTRACT_FIELD_ALIASES = {
    "parent": "parent",
    "decision_class": "decision_class",
    "validity_scope": "validity_scope",
    "requirement_validity": "validity_scope",
    "requirement": "requirement",
    "요구사항": "requirement",
    "rationale": "rationale",
    "근거": "rationale",
    "failure_prevented": "failure_prevented",
    "실패_방지": "failure_prevented",
    "assumptions": "assumptions",
    "가정": "assumptions",
    "derived_specs": "derived_specs",
    "derived_spec": "derived_specs",
    "파생_명세": "derived_specs",
    "revisit_when": "revisit_when",
    "재검토_조건": "revisit_when",
    "previous_identifiers": "previous_identifiers",
    "previous_identifier": "previous_identifiers",
    "requirement_reference": "requirement_reference",
    "loop_unit": "loop_unit",
    "merge_unit": "loop_unit",
}


CONTRACT_HEADING_ALIASES = {
    "spec": "spec",
    "specification": "spec",
    "명세": "spec",
    "tests": "checks",
    "test": "checks",
    "checks": "checks",
    "tests_checks": "checks",
    "테스트": "checks",
    "검사": "checks",
    "implementation": "implementation",
    "구현": "implementation",
    "review": "review",
    "review_focus": "review",
    "리뷰": "review",
    "non_goals": "non_goals",
    "non_goal": "non_goals",
    "비목표": "non_goals",
}


def parse_contract_fields(lines: list[str]) -> dict[str, str]:
    fields: dict[str, str] = {}
    in_fence = False
    pattern = re.compile(r"^\s*(?:[-*]\s+)?([^:\n]{1,80}):\s*(.*?)\s*$")

    for line in lines:
        if is_fence(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = pattern.match(line)
        if not match:
            continue
        alias = CONTRACT_FIELD_ALIASES.get(normalize_contract_label(match.group(1)))
        value = match.group(2).strip()
        if alias and value and alias not in fields:
            fields[alias] = value
    return fields


def parse_requirement_entries(path: Path, *, display_name: str | None = None) -> list[RequirementEntry]:
    text = path.read_text(encoding="utf-8")
    return requirement_entries_from_text(text, display_name or path.name)


def requirement_entries_from_text(text: str, display_name: str) -> list[RequirementEntry]:
    lines = text.splitlines()
    headings = markdown_headings(lines)
    entries: list[RequirementEntry] = []

    for heading_index, (start, level, heading, _field) in enumerate(headings):
        key: str | None = None
        title: str | None = None
        semantic = semantic_heading_parts(heading.strip())
        if semantic:
            key, title = semantic
        else:
            numeric = re.match(r"^(R\d+)\s*[:.]\s*(.+)$", heading.strip(), re.IGNORECASE)
            if numeric:
                key = numeric.group(1).upper()
                title = numeric.group(2).strip()
            else:
                candidate = re.match(r"^([^:\s]+)\s*:\s*(.+)$", heading.strip())
                if candidate and candidate.group(1).upper().startswith(("ROOT-REQ", "REQ-")):
                    key = candidate.group(1)
                    title = candidate.group(2).strip()
        if not key or title is None:
            continue

        end = len(lines)
        for next_start, next_level, _next_heading, _next_field in headings[heading_index + 1 :]:
            if next_level <= level:
                end = next_start
                break
        entries.append(
            RequirementEntry(
                key=key,
                title=title,
                file=display_name,
                line=start + 1,
                fields=parse_contract_fields(lines[start + 1 : end]),
            )
        )
    return entries


def split_identifiers(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def validate_requirement_hierarchy(entries: list[RequirementEntry]) -> tuple[list[ValidationIssue], dict[str, str]]:
    issues: list[ValidationIssue] = []
    aliases: dict[str, str] = {}
    primary: dict[str, RequirementEntry] = {}
    numeric_entries = [entry for entry in entries if NUMERIC_REQUIREMENT_RE.fullmatch(entry.key)]
    semantic_entries = [
        entry
        for entry in entries
        if ROOT_REQUIREMENT_RE.fullmatch(entry.key) or CHILD_REQUIREMENT_RE.fullmatch(entry.key)
    ]

    if not entries:
        issues.append(ValidationIssue("missing_hierarchy", "", "No numeric or semantic requirement entries were found."))
        return issues, aliases

    if numeric_entries and semantic_entries:
        issues.append(
            ValidationIssue(
                "mixed_hierarchy",
                entries[0].file,
                "One source-of-truth hierarchy must not mix numeric and semantic primary identifiers.",
            )
        )

    for entry in entries:
        valid_primary = (
            NUMERIC_REQUIREMENT_RE.fullmatch(entry.key)
            or ROOT_REQUIREMENT_RE.fullmatch(entry.key)
            or CHILD_REQUIREMENT_RE.fullmatch(entry.key)
        )
        if not valid_primary:
            issues.append(
                ValidationIssue(
                    "invalid_requirement_identifier",
                    entry.file,
                    f"Invalid requirement identifier {entry.key} at line {entry.line}.",
                )
            )
        if entry.key in primary:
            issues.append(
                ValidationIssue(
                    "duplicate_key",
                    entry.file,
                    f"Duplicate requirement identifier {entry.key} at line {entry.line}.",
                )
            )
        else:
            primary[entry.key] = entry

    if numeric_entries:
        roots = [entry for entry in numeric_entries if entry.key == "R0"]
        if len(roots) != 1:
            issues.append(
                ValidationIssue(
                    "numeric_root_count",
                    numeric_entries[0].file,
                    f"Numeric hierarchy must contain exactly one R0 entry; found {len(roots)}.",
                )
            )

    if semantic_entries:
        roots = [entry for entry in semantic_entries if ROOT_REQUIREMENT_RE.fullmatch(entry.key)]
        if len(roots) != 1:
            issues.append(
                ValidationIssue(
                    "semantic_root_count",
                    semantic_entries[0].file,
                    f"Semantic hierarchy must contain exactly one ROOT-REQ-* entry; found {len(roots)}.",
                )
            )

        for entry in semantic_entries:
            for field in SEMANTIC_REQUIRED_FIELDS:
                if not entry.fields.get(field):
                    issues.append(
                        ValidationIssue(
                            "missing_required_field",
                            entry.file,
                            f"{entry.key} is missing required field {field.replace('_', ' ').title()}.",
                        )
                    )

            parent = entry.fields.get("parent", "")
            decision_class = entry.fields.get("decision_class", "").rstrip(".").lower()
            if decision_class and decision_class != "durable requirement":
                issues.append(
                    ValidationIssue(
                        "invalid_root_decision_class"
                        if ROOT_REQUIREMENT_RE.fullmatch(entry.key)
                        else "invalid_durable_decision_class",
                        entry.file,
                        f"{entry.key} must use Decision class: Durable Requirement.",
                    )
                )
            if ROOT_REQUIREMENT_RE.fullmatch(entry.key):
                if parent.lower() != "none":
                    issues.append(
                        ValidationIssue("invalid_root_parent", entry.file, f"{entry.key} must use Parent: none.")
                    )
            elif parent.lower() == "none":
                issues.append(
                    ValidationIssue("invalid_child_parent", entry.file, f"{entry.key} must reference a parent requirement.")
                )

            validity = entry.fields.get("validity_scope", "").rstrip(".").lower()
            if validity and validity not in {"durable", "durable requirement"}:
                issues.append(
                    ValidationIssue(
                        "invalid_durable_validity",
                        entry.file,
                        f"{entry.key} must use Validity scope: Durable.",
                    )
                )

    for entry in entries:
        for alias in split_identifiers(entry.fields.get("previous_identifiers", "")):
            valid_alias = (
                NUMERIC_REQUIREMENT_RE.fullmatch(alias)
                or ROOT_REQUIREMENT_RE.fullmatch(alias)
                or CHILD_REQUIREMENT_RE.fullmatch(alias)
            )
            if not valid_alias:
                issues.append(
                    ValidationIssue("invalid_previous_identifier", entry.file, f"Invalid previous identifier {alias} on {entry.key}.")
                )
                continue
            if alias in primary or alias in aliases:
                issues.append(
                    ValidationIssue("duplicate_previous_identifier", entry.file, f"Previous identifier {alias} is already in use.")
                )
                continue
            aliases[alias] = entry.key

    if semantic_entries:
        semantic_primary = {entry.key for entry in semantic_entries}
        for entry in semantic_entries:
            parent = entry.fields.get("parent", "")
            if not parent or parent.lower() == "none":
                continue
            if parent not in semantic_primary:
                issues.append(
                    ValidationIssue("missing_parent", entry.file, f"{entry.key} references undefined parent {parent}.")
                )

        graph = {
            entry.key: entry.fields.get("parent", "")
            for entry in semantic_entries
            if entry.fields.get("parent", "").lower() != "none"
        }
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(key: str, trail: list[str]) -> None:
            if key in visited:
                return
            if key in visiting:
                cycle_start = trail.index(key) if key in trail else 0
                cycle = trail[cycle_start:] + [key]
                issues.append(
                    ValidationIssue("hierarchy_cycle", primary[key].file, f"Requirement hierarchy cycle: {' -> '.join(cycle)}.")
                )
                return
            visiting.add(key)
            parent = graph.get(key)
            if parent in graph:
                visit(parent, trail + [key])
            visiting.remove(key)
            visited.add(key)

        for key in graph:
            visit(key, [])

    return issues, aliases


def collect_active_loop_paths(loop_dir: Path, excluded: list[str]) -> list[Path]:
    if not loop_dir.is_dir():
        raise FileNotFoundError(f"No such active-loop directory: {loop_dir}")
    excluded_paths = {Path(item).as_posix().lstrip("./") for item in excluded}
    paths: list[Path] = []
    for path in sorted(candidate for candidate in loop_dir.rglob("*") if candidate.is_file()):
        if path.suffix.lower() != ".md":
            continue
        relative = path.relative_to(loop_dir)
        if path.name.lower() == "readme.md":
            continue
        if any(part.startswith(".") for part in relative.parts):
            continue
        if relative.as_posix() in excluded_paths:
            continue
        paths.append(path)
    return paths


def validate_active_loops(
    loop_dir: Path,
    loop_paths: list[Path],
    valid_identifiers: set[str],
    loop_name_pattern: re.Pattern[str] | None,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for path in loop_paths:
        relative = path.relative_to(loop_dir).as_posix()
        if loop_name_pattern and not loop_name_pattern.fullmatch(path.name):
            issues.append(
                ValidationIssue(
                    "invalid_loop_filename",
                    relative,
                    f"Loop filename does not match configured pattern {loop_name_pattern.pattern}.",
                )
            )

        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        fields = parse_contract_fields(lines)
        reference = fields.get("requirement_reference")
        if not reference:
            issues.append(
                ValidationIssue("missing_loop_metadata", relative, "Loop is missing Requirement reference metadata.")
            )
        elif reference not in valid_identifiers:
            issues.append(
                ValidationIssue(
                    "undefined_requirement_reference",
                    relative,
                    f"Loop references undefined requirement {reference}.",
                )
            )
        if not fields.get("loop_unit"):
            issues.append(ValidationIssue("missing_loop_metadata", relative, "Loop is missing Loop unit metadata."))

        present_headings = {
            CONTRACT_HEADING_ALIASES.get(normalize_contract_label(heading))
            for _line, _level, heading, _field in markdown_headings(lines)
        }
        for required in LOOP_REQUIRED_HEADINGS:
            if required not in present_headings:
                issues.append(
                    ValidationIssue(
                        "missing_loop_section",
                        relative,
                        f"Loop is missing required {required.replace('_', ' ').title()} section.",
                    )
                )
    return issues


def collect_requirement_source_paths(sources: list[Path]) -> list[Path]:
    paths: dict[Path, Path] = {}
    for source in sources:
        if source.is_file():
            if source.suffix.lower() != ".md":
                raise ValueError(f"Requirement source must be Markdown: {source}")
            paths[source.resolve()] = source
            continue
        if not source.is_dir():
            raise FileNotFoundError(f"No such requirement source: {source}")
        for candidate in sorted(source.rglob("*")):
            if not candidate.is_file() or candidate.suffix.lower() != ".md":
                continue
            relative = candidate.relative_to(source)
            if candidate.name.lower() == "readme.md":
                continue
            if any(part.startswith(".") for part in relative.parts):
                continue
            paths[candidate.resolve()] = candidate
    return [paths[key] for key in sorted(paths, key=lambda item: item.as_posix())]


def validate_structure(
    requirement_sources: list[Path],
    loop_dir: Path | None,
    excluded: list[str],
    loop_name_pattern: str | None = None,
) -> tuple[list[ValidationIssue], list[Path]]:
    if loop_dir is None and (excluded or loop_name_pattern):
        raise ValueError("Loop exclusion and filename options require --loops.")
    source_paths = collect_requirement_source_paths(requirement_sources)
    entries = [
        entry
        for path in source_paths
        for entry in parse_requirement_entries(path, display_name=path.as_posix())
    ]
    issues, _aliases = validate_requirement_hierarchy(entries)
    if loop_dir is None:
        return issues, []
    loop_paths = collect_active_loop_paths(loop_dir, excluded)
    valid_identifiers = {entry.key for entry in entries}
    compiled_pattern = re.compile(loop_name_pattern) if loop_name_pattern else None
    issues.extend(validate_active_loops(loop_dir, loop_paths, valid_identifiers, compiled_pattern))
    return issues, loop_paths


def render_validation_result(
    command: str,
    issues: list[ValidationIssue],
    active_loops: list[Path],
    loop_dir: Path | None,
) -> str:
    lines = [f"# RDD {command.title()}", ""]
    if issues:
        lines.append("Structural contract violations:")
        for issue in issues:
            location = f"{issue.file}: " if issue.file else ""
            lines.append(f"- [{issue.code}] {location}{issue.message}")
    else:
        lines.append("No structural contract violations found.")
    if loop_dir is None:
        lines.extend(["", "Active loop validation: not requested."])
    else:
        lines.extend(["", f"Active loop documents: {len(active_loops)}"])
    if active_loops and loop_dir is not None:
        lines.extend(f"- {path.relative_to(loop_dir).as_posix()}" for path in active_loops)
    return "\n".join(lines).rstrip() + "\n"


def render_section_items(items: list[dict], max_items: int, max_chars: int) -> str:
    rendered: list[str] = []
    for item in items[:max_items]:
        text = shorten(item["text"].replace("\n", " "), width=max_chars, placeholder=" ...")
        rendered.append(f"- `{item['file']}` / {item['heading']}: {text}")
    if len(items) > max_items:
        rendered.append(f"- ... {len(items) - max_items} more")
    return "\n".join(rendered)


def render_trace_markdown(trace: dict, max_items: int, max_chars: int) -> str:
    lines = [
        "# RDD Compact Trace",
        "",
        f"Source: `{trace['source']}`",
        f"Files scanned: {len(trace['files'])}",
        "",
    ]
    fields: dict = trace["fields"]
    for field, label in FIELD_LABELS.items():
        if field not in fields:
            continue
        lines.extend([f"## {label}", render_section_items(fields[field], max_items, max_chars), ""])
    lines.extend(render_gap_markdown(trace))
    return "\n".join(lines).rstrip() + "\n"


def render_gap_markdown(trace: dict) -> list[str]:
    gaps = trace["gaps"]
    if not gaps:
        return ["## Boundary clarification", "No required trace gaps found.", ""]
    lines = ["## Boundary clarification needed"]
    for gap in gaps:
        label = gap["label"]
        kind = gap["kind"]
        question = gap["question"]
        prefix = "Conditional" if kind == "conditional" else "Missing"
        lines.append(f"- {prefix}: {label} - {question}")
    lines.append("")
    return lines


def render_recommendation_markdown(trace: dict) -> list[str]:
    recommendations = trace.get("recommendations", [])
    if not recommendations:
        return []

    lines = ["## RDD review recommendations"]
    for item in recommendations:
        lines.append(f"- {item['message']} Guide: `{item['guide']}`")
    lines.append("")
    return lines


def render_gaps_markdown(trace: dict) -> str:
    lines = ["# RDD Trace Gaps", "", f"Source: `{trace['source']}`", ""]
    lines.extend(render_gap_markdown(trace))
    lines.extend(render_recommendation_markdown(trace))
    return "\n".join(lines).rstrip() + "\n"


def first_text(trace: dict, field: str, max_chars: int) -> str:
    items = trace["fields"].get(field, [])
    if not items:
        return f"[Missing] {GAP_QUESTIONS.get(field, 'Clarify this field.')}"
    chunks = []
    for item in items[:3]:
        text = shorten(item["text"].replace("\n", " "), width=max_chars, placeholder=" ...")
        chunks.append(f"- {text}")
    return "\n".join(chunks)


def render_prompt_markdown(trace: dict, max_chars: int) -> str:
    fields = (
        ("Root goal", "root_goal"),
        ("Requirement", "requirement"),
        ("Rationale", "rationale"),
        ("Failure prevented", "failure_prevented"),
        ("Spec", "spec"),
        ("Tests / Checks", "checks"),
        ("Non-goals", "non_goals"),
        ("Automation boundary", "automation_boundary"),
    )
    lines = [
        "# RDD Coding Prompt",
        "",
        "Work on this task as a requirement-driven loop.",
        "",
    ]
    for label, field in fields:
        lines.extend([f"## {label}", first_text(trace, field, max_chars), ""])
    lines.extend(
        [
            "## Instructions",
            "- Keep the requirement stable for this loop.",
            "- Refine specs and tests only when they still express the same requirement.",
            "- If the root goal, rationale, failure prevented, or automation boundary is unclear, ask boundary clarification questions before implementation.",
            "- Do not treat implementation choices as requirements unless their rationale is explicit.",
            "- Preserve non-goals and report requirement changes before expanding scope.",
            "",
            "## Final trace",
            "Summarize: Requirement -> Spec -> Tests/Checks -> Implementation",
            "",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def emit_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def command_trace(args: argparse.Namespace) -> int:
    trace = build_trace(args.path)
    if args.json:
        emit_json(trace)
    else:
        print(render_trace_markdown(trace, args.max_items, args.max_chars), end="")
    return 0


def command_gaps(args: argparse.Namespace) -> int:
    trace = build_trace(args.path)
    if args.json:
        emit_json(
            {
                "schema_version": trace["schema_version"],
                "source": trace["source"],
                "gaps": trace["gaps"],
                "recommendations": trace["recommendations"],
                "boundary_questions": trace["boundary_questions"],
            }
        )
    else:
        print(render_gaps_markdown(trace), end="")
    return 0


def command_prompt(args: argparse.Namespace) -> int:
    trace = build_trace(args.path)
    prompt = render_prompt_markdown(trace, args.max_chars)
    if args.json:
        emit_json(
            {
                "schema_version": trace["schema_version"],
                "source": trace["source"],
                "prompt": prompt,
                "trace": trace,
            }
        )
    else:
        print(prompt, end="")
    return 0


def command_validate(args: argparse.Namespace) -> int:
    issues, active_loops = validate_structure(
        args.paths,
        args.loops,
        args.exclude_loop,
        args.loop_name_pattern,
    )
    print(render_validation_result("validate", issues, active_loops, args.loops), end="")
    return 1 if issues else 0


def command_ready(args: argparse.Namespace) -> int:
    issues, active_loops = validate_structure(
        args.paths,
        args.loops,
        args.exclude_loop,
        args.loop_name_pattern,
    )
    for path in active_loops:
        issues.append(
            ValidationIssue(
                "active_loop_remaining",
                path.relative_to(args.loops).as_posix(),
                "Ready requires the configured active-loop directory to contain no loop documents.",
            )
        )
    print(render_validation_result("ready", issues, active_loops, args.loops), end="")
    return 1 if issues else 0


PR_SCHEMA_VERSION = "rdd.pr.v1"

PR_TRACE_HEADING = "rdd trace"

PR_FIELD_LABELS = {
    "goal": "Goal",
    "reference": "Requirement reference",
    "statement": "Requirement",
    "scope": "Scope",
    "non_goals": "Non-goals",
    "spec": "Spec",
    "evidence": "Acceptance evidence",
    "requirement_changes": "Requirement changes",
    "behavior": "Behavior",
    "decision": "Requirement decision",
    "test_changes": "Test changes",
}

PR_FIELD_ALIASES = {
    **{label.lower(): field for field, label in PR_FIELD_LABELS.items()},
    "non goals": "non_goals",
    "목표": "goal",
    "요구사항 참조": "reference",
    "요구사항": "statement",
    "범위": "scope",
    "비목표": "non_goals",
    "명세": "spec",
    "인수 증거": "evidence",
    "요구사항 변경": "requirement_changes",
    "동작": "behavior",
    "요구사항 판단": "decision",
    "테스트 변경": "test_changes",
}

PR_ALWAYS_REQUIRED = (
    "goal",
    "reference",
    "scope",
    "non_goals",
    "spec",
    "evidence",
    "requirement_changes",
    "behavior",
    "test_changes",
)

PR_NOT_CHECKED = (
    "Whether the requirement, spec, implementation, and evidence agree in meaning.",
    "Whether behavior actually changed, or whether a requirement edit is material.",
    "Whether acceptance evidence is true, reproducible, or sufficient; links are not opened.",
    "Whether a user or stakeholder approved any change.",
)

NONE_VALUES = {"none", "없음"}


@dataclass
class Finding:
    code: str
    severity: str
    message: str
    field: str = ""
    identifier: str = ""


def run_git(repo: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "--literal-pathspecs", "-C", str(repo), *args],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"git {args[0]} failed: {detail or 'no matching commit'}")
    return result.stdout


def resolve_commit(repo: Path, ref: str) -> str:
    return run_git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()


def repo_relative(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Path must be relative to the repository root: {value}")
    return path.as_posix()


def tree_entries(repo: Path, commit: str, source: str) -> list[tuple[str, str]]:
    output = run_git(repo, "ls-tree", "-r", "-z", "--full-tree", commit, "--", source)
    entries: list[tuple[str, str]] = []
    for record in output.split(b"\0"):
        if not record:
            continue
        meta, _tab, name = record.partition(b"\t")
        entries.append((meta.split()[0].decode(), name.decode("utf-8")))
    return entries


def requirements_at_commit(repo: Path, commit: str, sources: list[str]) -> tuple[list[RequirementEntry], set[str]]:
    """Read requirement entries from a commit, using the same source rules as `validate`."""
    paths: set[str] = set()
    found: set[str] = set()
    for source in sources:
        for mode, name in tree_entries(repo, commit, source):
            explicit = name == source
            relative = PurePosixPath(name) if explicit or source == "." else PurePosixPath(name).relative_to(source)
            is_markdown = name.lower().endswith(".md")
            if explicit and not is_markdown:
                raise ValueError(f"Requirement source must be Markdown: {source}")
            if not explicit and (
                not is_markdown
                or relative.name.lower() == "readme.md"
                or any(part.startswith(".") for part in relative.parts)
            ):
                continue
            if not mode.startswith("100"):
                raise ValueError(f"Requirement source must be a regular file: {name}")
            paths.add(name)
            found.add(source)

    entries: list[RequirementEntry] = []
    for name in sorted(paths):
        text = run_git(repo, "cat-file", "blob", f"{commit}:{name}").decode("utf-8")
        entries.extend(requirement_entries_from_text(text, name))
    return entries, found


def requirement_blocks(repo: Path, commit: str, entries: list[RequirementEntry]) -> dict[str, list[str]]:
    """Return the own text of each entry: title and body, without nested headings' requirements."""
    blocks: dict[str, list[str]] = {}
    cache: dict[str, list[str]] = {}
    starts: dict[str, set[int]] = {}
    for entry in entries:
        starts.setdefault(entry.file, set()).add(entry.line - 1)

    for entry in entries:
        if entry.file not in cache:
            cache[entry.file] = run_git(repo, "cat-file", "blob", f"{commit}:{entry.file}").decode("utf-8").splitlines()
        lines = cache[entry.file]
        start = entry.line - 1
        level = len(lines[start]) - len(lines[start].lstrip("#"))
        end = len(lines)
        for next_start, next_level, _heading, _field in markdown_headings(lines):
            if next_start > start and (next_level <= level or next_start in starts[entry.file]):
                end = next_start
                break
        body = [line.rstrip() for line in lines[start + 1 : end] if line.strip()]
        blocks.setdefault(entry.key, []).append("\n".join([entry.title, *body]))
    return {key: sorted(value) for key, value in blocks.items()}


def parse_pr_trace(text: str) -> tuple[dict[str, str], list[Finding]]:
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", text.lstrip("\ufeff"), flags=re.DOTALL)
    lines = text.splitlines()
    headings = markdown_headings(lines)
    matches = [item for item in headings if normalize_heading(item[2]) == PR_TRACE_HEADING]
    if len(matches) != 1:
        code = "ambiguous_trace" if matches else "missing_trace"
        message = f"Expected exactly one 'RDD trace' heading; found {len(matches)}."
        return {}, [Finding(code, "error", message)]

    start, level, _heading, _field = matches[0]
    end = next((index for index, depth, _h, _f in headings if index > start and depth <= level), len(lines))
    heading_lines = {index for index, _depth, _h, _f in headings}

    values: dict[str, list[str]] = {}
    findings: list[Finding] = []
    current: list[str] | None = None
    in_fence = False
    for index in range(start + 1, end):
        line = lines[index]
        if is_fence(line):
            in_fence = not in_fence
            continue
        if in_fence or not line.strip():
            continue
        if index in heading_lines:
            current = None
            continue
        if line[0] in " \t":
            if current is not None:
                current.append(line.strip())
            continue
        match = re.match(r"^(?:[-*]\s+)?([^:\n]{1,60}):(.*)$", line)
        field = PR_FIELD_ALIASES.get(normalize_heading(match.group(1))) if match else None
        if not match or not field:
            current = None
            continue
        if field in values:
            findings.append(
                Finding("duplicate_field", "error", f"{PR_FIELD_LABELS[field]} is declared more than once.", field)
            )
        current = values.setdefault(field, [])
        current.append(match.group(2).strip().lstrip("*").strip())

    return {field: "\n".join(part for part in parts if part) for field, parts in values.items()}, findings


def is_unfilled(field: str, value: str) -> bool:
    """Detect empty or placeholder values. A filled value is not thereby a true one."""
    if re.search(r"\b(?:TODO|TBD|FIXME)\b", re.sub(r"`[^`]*`", "", value)):
        return True
    if field == "evidence" and re.search(r"\[ \]", value):
        return True

    placeholder = r"todo|tbd|fixme|xxx|n/?a|pending|unknown|[-?_.…]+|<(?!https?:)[^>]*>|\[[^\]]*\]"
    if field not in {"non_goals", "requirement_changes", "test_changes"}:
        placeholder += "|none|없음"

    meaningful = False
    for line in value.splitlines():
        item = re.sub(r"^(?:[-*+]|\d+[.)])(?:\s+|$)", "", line.strip())
        item = re.sub(r"^\[[xX ]\](?:\s+|$)", "", item).strip(" `*_")
        if field == "evidence" and re.match(r"(?:unknown|pending|not (?:yet|run|verified))\b", item, re.IGNORECASE):
            return True
        if item and not re.fullmatch(rf"(?:{placeholder})[.!]?", item, re.IGNORECASE):
            meaningful = True
    return not meaningful


def plain_value(value: str) -> str:
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", value).replace("`", "").strip()


def parse_identifier(value: str) -> str | None:
    value = value.strip()
    if NUMERIC_REQUIREMENT_RE.fullmatch(value):
        return value.upper()
    if ROOT_REQUIREMENT_RE.fullmatch(value) or CHILD_REQUIREMENT_RE.fullmatch(value):
        return value
    return None


def parse_change_declaration(value: str) -> tuple[dict[str, set[str]], list[Finding]]:
    declared: dict[str, set[str]] = {"added": set(), "changed": set(), "removed": set()}
    findings: list[Finding] = []
    value = plain_value(value)
    if value.rstrip(".").lower() in NONE_VALUES:
        return declared, findings

    seen: set[str] = set()
    for chunk in re.split(r"[;\n]", value):
        chunk = re.sub(r"^[-*]\s+", "", chunk.strip()).rstrip(".")
        if not chunk:
            continue
        match = re.fullmatch(r"(added|changed|removed)\s*:?\s+(.+)", chunk, re.IGNORECASE)
        identifiers = [parse_identifier(item) for item in match.group(2).split(",")] if match else []
        if not match or not all(identifiers):
            findings.append(
                Finding(
                    "invalid_change_declaration",
                    "error",
                    "Use 'none' or 'added ID, ID; changed ID; removed ID'.",
                    "requirement_changes",
                )
            )
            continue
        for identifier in identifiers:
            if identifier in seen:
                findings.append(
                    Finding(
                        "ambiguous_change_declaration",
                        "error",
                        f"{identifier} is declared more than once.",
                        "requirement_changes",
                        identifier,
                    )
                )
            seen.add(identifier)
            declared[match.group(1).lower()].add(identifier)
    return declared, findings


def check_pr(
    repo: Path,
    base: str,
    head: str,
    sources: list[str],
    trace_text: str,
    test_paths: list[str],
) -> dict:
    repo = Path(run_git(repo, "rev-parse", "--show-toplevel").decode().rstrip("\n"))
    base_sha = resolve_commit(repo, base)
    head_sha = resolve_commit(repo, head)
    merge_base = run_git(repo, "merge-base", base_sha, head_sha).decode().strip()
    sources = [repo_relative(source) for source in sources]
    test_paths = [repo_relative(path) for path in test_paths]

    old_entries, old_found = requirements_at_commit(repo, merge_base, sources)
    new_entries, new_found = requirements_at_commit(repo, head_sha, sources)
    for source in sources:
        if source not in old_found | new_found:
            raise ValueError(f"No requirement source at base or head: {source}")

    old = requirement_blocks(repo, merge_base, old_entries)
    new = requirement_blocks(repo, head_sha, new_entries)
    detected = {
        "added": set(new) - set(old),
        "changed": {key for key in set(old) & set(new) if old[key] != new[key]},
        "removed": set(old) - set(new),
    }

    findings: list[Finding] = []
    if sources and not old and not new:
        findings.append(Finding("missing_hierarchy", "error", "No requirement entries found in the given sources."))
    for key, blocks in sorted(new.items()):
        if len(blocks) > 1:
            findings.append(
                Finding("duplicate_identifier", "error", f"{key} is defined more than once at head.", identifier=key)
            )
    if any(NUMERIC_REQUIREMENT_RE.fullmatch(key) for key in new) and any(
        not NUMERIC_REQUIREMENT_RE.fullmatch(key) for key in new
    ):
        findings.append(Finding("mixed_hierarchy", "error", "Head mixes numeric and semantic identifiers."))

    values, trace_findings = parse_pr_trace(trace_text)
    findings.extend(trace_findings)
    has_trace = not any(item.code in {"missing_trace", "ambiguous_trace"} for item in trace_findings)

    references: list[str] = []
    loop_local = False
    declared: dict[str, set[str]] = {"added": set(), "changed": set(), "removed": set()}
    behavior = ""

    def usable(field: str) -> bool:
        return field in values and not is_unfilled(field, values[field])

    def require(field: str) -> None:
        if not usable(field):
            findings.append(
                Finding(
                    "placeholder_field" if values.get(field) else "missing_field",
                    "error",
                    f"{PR_FIELD_LABELS[field]} needs a filled value.",
                    field,
                )
            )

    if has_trace:
        for field in PR_ALWAYS_REQUIRED:
            require(field)

        if usable("reference"):
            value = plain_value(values["reference"])
            if value.lower() == "loop-local":
                loop_local = True
                require("statement")
            else:
                for item in re.split(r"[,\n]", value):
                    item = re.sub(r"^[-*]\s+", "", item.strip())
                    if not item:
                        continue
                    identifier = parse_identifier(item)
                    if not identifier:
                        findings.append(
                            Finding(
                                "invalid_requirement_reference",
                                "error",
                                "Use comma-separated requirement identifiers, or 'loop-local' alone.",
                                "reference",
                            )
                        )
                    elif identifier in references:
                        findings.append(
                            Finding(
                                "ambiguous_requirement_reference",
                                "error",
                                f"{identifier} is referenced more than once.",
                                "reference",
                                identifier,
                            )
                        )
                    else:
                        references.append(identifier)

        if usable("requirement_changes"):
            declared, declaration_findings = parse_change_declaration(values["requirement_changes"])
            findings.extend(declaration_findings)
            for kind in ("added", "changed", "removed"):
                for key in sorted(detected[kind] - declared[kind]):
                    findings.append(
                        Finding(
                            "undeclared_requirement_change",
                            "error",
                            f"{key} was {kind} but is not declared as {kind}.",
                            "requirement_changes",
                            key,
                        )
                    )
                for key in sorted(declared[kind] - detected[kind]):
                    findings.append(
                        Finding(
                            "unmatched_requirement_change",
                            "error",
                            f"{key} is declared {kind}, but the sources do not show that.",
                            "requirement_changes",
                            key,
                        )
                    )

        aliases = {
            alias: entry.key
            for entry in new_entries
            for alias in split_identifiers(entry.fields.get("previous_identifiers", ""))
        }
        for identifier in references:
            if identifier in new or (identifier in old and identifier in declared["removed"]):
                continue
            hint = f" It is a previous identifier of {aliases[identifier]}." if identifier in aliases else ""
            findings.append(
                Finding(
                    "undefined_requirement_reference",
                    "error",
                    f"{identifier} is not defined at head.{hint}",
                    "reference",
                    identifier,
                )
            )

        if usable("behavior"):
            behavior = plain_value(values["behavior"]).rstrip(".").lower()
            if behavior not in {"changed", "unchanged"}:
                findings.append(
                    Finding("invalid_behavior", "error", "Behavior must be 'changed' or 'unchanged'.", "behavior")
                )
                behavior = ""
        if behavior == "changed" or any(detected.values()):
            require("decision")

    changed_tests: list[str] = []
    if test_paths:
        for path in test_paths:
            if not tree_entries(repo, merge_base, path) and not tree_entries(repo, head_sha, path):
                raise ValueError(f"No test path at base or head: {path}")
        output = run_git(repo, "diff", "--name-only", "--no-renames", "-z", merge_base, head_sha, "--", *test_paths)
        changed_tests = [name.decode("utf-8") for name in output.split(b"\0") if name]
        if usable("test_changes"):
            says_none = plain_value(values["test_changes"]).rstrip(".").lower() in NONE_VALUES
            if says_none and changed_tests:
                findings.append(
                    Finding(
                        "undeclared_test_change",
                        "error",
                        f"Test changes says none, but {len(changed_tests)} file(s) changed under the test paths.",
                        "test_changes",
                    )
                )
            elif not says_none and not changed_tests:
                findings.append(
                    Finding(
                        "unmatched_test_change",
                        "warning",
                        "Test changes are declared, but no file changed under the test paths.",
                        "test_changes",
                    )
                )

    ready = not any(item.severity == "error" for item in findings)
    return {
        "schema_version": PR_SCHEMA_VERSION,
        "status": "ready" if ready else "not_ready",
        "base": base_sha,
        "head": head_sha,
        "merge_base": merge_base,
        "requirement_sources": sources,
        "requirement_changes": {kind: sorted(keys) for kind, keys in detected.items()},
        "references": references,
        "loop_local": loop_local,
        "behavior_declared": behavior or None,
        "test_paths": test_paths,
        "changed_test_files": changed_tests,
        "findings": [asdict(item) for item in findings],
        "not_checked": list(PR_NOT_CHECKED),
    }


def render_pr_markdown(result: dict) -> str:
    lines = [
        "# RDD Check PR",
        "",
        f"Status: {result['status']} (mode: {result['mode']})",
        f"Compared: {result['merge_base']}..{result['head']}",
    ]
    for kind, keys in result["requirement_changes"].items():
        lines.append(f"Requirements {kind}: {', '.join(keys) or 'none'}")
    lines.append("")
    if result["findings"]:
        lines.append("Findings:")
        lines.extend(f"- {item['severity']} [{item['code']}] {item['message']}" for item in result["findings"])
    else:
        lines.append("No trace consistency findings.")
    lines.extend(["", "Not checked:"])
    lines.extend(f"- {item}" for item in result["not_checked"])
    return "\n".join(lines) + "\n"


def command_check_pr(args: argparse.Namespace) -> int:
    trace_text = sys.stdin.read() if args.trace == "-" else Path(args.trace).read_text(encoding="utf-8")
    result = check_pr(args.repo, args.base, args.head, args.requirements, trace_text, args.tests)
    result["mode"] = "warn" if args.warn else "ready"
    if args.json:
        emit_json(result)
    else:
        print(render_pr_markdown(result), end="")
    return 0 if args.warn or result["status"] == "ready" else 1


def add_common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("path", type=Path, help="Markdown file or directory to scan.")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of Markdown.")
    parser.add_argument("--max-items", type=int, default=5, help="Maximum sections per field in Markdown output.")
    parser.add_argument("--max-chars", type=int, default=700, help="Maximum characters per extracted section preview.")


def add_guard_options(parser: argparse.ArgumentParser, *, loops_required: bool) -> None:
    parser.add_argument(
        "paths",
        type=Path,
        nargs="+",
        help="One or more source-of-truth requirement Markdown files or directories.",
    )
    parser.add_argument(
        "--loops",
        type=Path,
        required=loops_required,
        help="Configured active-loop directory.",
    )
    parser.add_argument(
        "--exclude-loop",
        action="append",
        default=[],
        metavar="RELATIVE_PATH",
        help="Support file to exclude relative to the active-loop directory; repeat as needed.",
    )
    parser.add_argument(
        "--loop-name-pattern",
        help="Optional regular expression that every active-loop filename must match.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only RDD trace extraction helper.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    trace = subparsers.add_parser("trace", help="Extract a compact RDD trace.")
    add_common_options(trace)
    trace.set_defaults(func=command_trace)

    prompt = subparsers.add_parser("prompt", help="Build a compact RDD coding prompt.")
    add_common_options(prompt)
    prompt.set_defaults(func=command_prompt)

    gaps = subparsers.add_parser("gaps", help="Report missing RDD trace fields.")
    add_common_options(gaps)
    gaps.set_defaults(func=command_gaps)

    validate = subparsers.add_parser("validate", help="Validate requirement hierarchy and active-loop structure.")
    add_guard_options(validate, loops_required=False)
    validate.set_defaults(func=command_validate)

    ready = subparsers.add_parser("ready", help="Validate structure and require no active loop documents.")
    add_guard_options(ready, loops_required=True)
    ready.set_defaults(func=command_ready)

    check = subparsers.add_parser("check-pr", help="Check a PR trace against requirement changes between commits.")
    check.add_argument("--base", required=True, help="Base commit; comparison starts at its merge base with head.")
    check.add_argument("--head", required=True, help="Head commit.")
    check.add_argument("--trace", required=True, help="File holding the PR description, or - for stdin.")
    check.add_argument("--repo", type=Path, default=Path("."), help="Git repository to read.")
    check.add_argument(
        "--requirements",
        action="append",
        default=[],
        metavar="PATH",
        help="Repository-relative requirement file or directory; repeat as needed.",
    )
    check.add_argument(
        "--tests",
        action="append",
        default=[],
        metavar="PATH",
        help="Repository-relative test path whose changes must be declared; repeat as needed.",
    )
    check.add_argument("--warn", action="store_true", help="Report findings but exit 0.")
    check.add_argument("--json", action="store_true", help="Emit JSON instead of Markdown.")
    check.set_defaults(func=command_check_pr)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    guard = args.command in {"validate", "ready", "check-pr"}
    try:
        return args.func(args)
    except Exception as exc:
        if not guard and not isinstance(exc, OSError):
            raise
        print(f"rdd: {exc}", file=sys.stderr)
        if args.command == "check-pr" and args.json:
            emit_json({"schema_version": PR_SCHEMA_VERSION, "status": "error", "error": str(exc)})
        return 2 if guard else 1


if __name__ == "__main__":
    raise SystemExit(main())
