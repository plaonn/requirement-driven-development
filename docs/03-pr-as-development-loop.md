# PR as a Development Loop

In RDD, a pull request is not just a bundle of code changes. It is a small development loop with a traceable purpose:

```text
Need / Goal -> Requirement -> Spec -> Implementation -> Test / Acceptance Evidence -> Review
```

This is the semantic trace for review, not a required execution order. Tests may be designed before implementation, and evidence may come from any observable check that directly bears on the requirement.

## One stable purpose

A PR should have one stable loop requirement linked to one coherent need or goal context. The requirement may concern a feature, bug fix, refactoring, migration, documentation change, or operational improvement.

The important point is not that the PR is tiny. The important point is that reviewers can tell what requirement defines the loop boundary.

## PR traceability

A good PR description should expose the path from intent to code:

```text
Need / goal context:
  What stakeholder problem, desire, or desired outcome justifies this loop?

Requirement:
  What capability, quality, constraint, or condition must this PR satisfy?

Spec:
  What rules, contracts, boundaries, or acceptance criteria express the requirement?

Tests:
  What checks protect those rules?

Implementation:
  What changed to satisfy the tests and requirement?

Non-goals:
  What is intentionally out of scope?

Requirement changes discovered:
  Did implementation or review show that the original requirement needs to change?
```

A project that wants a mechanical guard can optionally put [the compact trace block](../templates/rdd_trace.md) in the description and run [`check-pr`](../tools/rdd/README.md#pull-request-check). It checks that declarations are filled and match requirement file changes. It does not judge meaning, so it does not replace review.

## When there is no PR

RDD does not require a pull request. A solo project, local-only repository, or agent-driven workflow can use the same loop at task, change-set, or small iteration scale:

```text
Requirement -> Spec / acceptance -> Implementation -> Checks / evidence -> Review -> Record
```

In that workflow, the PR description is replaced by another review surface, such as a task note, agent final trace, commit message body, or local change log. A loop may produce one commit, several commits, or a final squashed commit. The important point is that the boundary decision remains visible before the change is treated as complete.

A small leaf loop does not need a separate `REQUIREMENTS.md`, active-loop file, or heavyweight artifact. A compact record in the existing PR, task, commit, or agent review surface is enough when it makes the requirement and direct acceptance evidence visible. Larger or more abstract work may justify durable requirement documents, decision records, or a fuller loop artifact.

A useful no-PR loop trace is:

```text
Need / goal context:
  What stakeholder problem, desire, or desired outcome justifies this loop?

Requirement:
  What stable, normative condition must this loop satisfy?

Spec / acceptance:
  What rules, boundaries, and observable acceptance conditions express the requirement?

Checks / evidence:
  What tests, builds, manual checks, or document reviews directly establish whether it is satisfied?

Implementation:
  What changed?

Non-goals:
  What related work was intentionally left out?

Follow-ups:
  What discoveries belong to later loops?
```

The trace does not need to be long every time, and it does not have to live in every commit. Small obvious changes can stay lightweight. The trace becomes important when the requirement, boundary, or future design implication would otherwise be hard to reconstruct. If direct evidence is missing, record the requirement as `unknown`; do not infer satisfaction from implementation progress, passing tests that do not cover it, commit creation, or task completion.

## Loop record retention

RDD does not prescribe one retention policy for loop records. A project may choose any of these patterns:

- **Persistent record** - retain completed loop traces.
- **Disposable active loop** - treat the presence of a loop file as active work, promote surviving truth, and delete the loop file after review.
- **Selective retention** - retain only records whose audit, safety, or long-term decision value justifies it.

All three patterns preserve the same completion invariant: the requirement boundary and direct requirement-to-evidence trace must be reviewable before completion, and information that should outlive the loop must move to an appropriate current-truth surface. Promote durable needs and requirements to requirement documents, current contracts to docs and tests, implementation behavior to code, and long-lived architectural decisions to a decision document when one is justified. Loop-local notes that have no continuing value may disappear with a disposable loop.

A disposable loop file is an active working surface, not a required archive. One loop should normally describe one loop unit, such as one pull request, task, ticket, or local change set. If one durable requirement spans several loop units, use a separate loop record for each unit and let each record reference the same durable requirement. Structural tooling may treat any loop file in the configured active-loop directory as active work, but it must not infer semantic correctness, checkbox completion, or whether truth promotion is complete. Filename conventions remain project policy rather than an RDD invariant.

## Recommended PR structure

Use this structure when a PR is large enough that reviewers need explicit context:

```text
# Need / goal context

# Requirement

# Spec

# Tests / acceptance evidence

# Implementation

# Non-goals

# Requirement changes discovered

# Review focus
```

The goal is not ceremony. The goal is to make scope and traceability reviewable.

## Scope creep detection

Scope creep often appears as useful-looking work that is not connected to the requirement.

Reviewers should watch for:

- unrelated behavior changes,
- refactoring that changes behavior without saying so,
- bug fixes discovered during implementation but folded into the same PR,
- tests that protect behavior outside the stated requirement,
- delivery signals being mistaken for direct requirement evidence,
- expanded API behavior not mentioned in the spec,
- documentation claims broader than the implemented change.

When this happens, the team should decide whether the PR requirement changed or whether the extra work should move to a follow-up loop.

## Split, re-scope, or follow up

When the work no longer fits the original requirement, choose one of these paths:

- **Split** when unrelated requirements can be reviewed independently.
- **Re-scope** when the original requirement was incomplete and the current PR should explicitly own the new boundary.
- **Create a follow-up** when the discovery is valid but not needed to satisfy the current requirement.

RDD does not require every discovery to become a new PR. It requires the boundary decision to be explicit.

## Reviewer responsibility

Reviewers should check code quality, but they should also check requirement traceability:

- Is the driving requirement clear?
- Does the spec express that requirement?
- Do the tests protect meaningful rules?
- Does the implementation satisfy the requirement without hidden scope growth?
- Does the evidence directly support the requirement, and is `unknown` kept separate from `satisfied`?
- Did the requirement change during implementation?

A technically clean PR can still be a poor RDD loop if it solves a different problem than the one it started with. Review the result backward as well as forward:

```text
Implementation / evidence -> Spec / acceptance -> Requirement -> Goal / Outcome
```
