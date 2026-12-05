# SPECS.md — [ID-01] Feature Title

- **Status:** `DRAFT` | `APPROVED` | `IN_PROGRESS` | `VERIFIED`
- **Branch:** `feat/feature-name`
- **Date:** `YYYY-MM-DD`

## 1. Intent & Scope
- **Why:** What problem this solves and what observable value it adds.
- **In Scope:**
  - Specific capability A
  - Specific capability B
- **Non-Goals (Out of Scope):**
  - Explicit exclusions to prevent scope creep
- **Open Questions / Clarifications:**
  - `[NEEDS CLARIFICATION]`: Any unresolved question blocking implementation (leave empty once resolved).

## 2. Behavioral Requirements & Acceptance Criteria
Every criterion must be testable against the running app:
- [ ] **AC-1:** Given [initial state/input], when [action occurs], then [observable result].
- [ ] **AC-2:** Given [error/edge condition], when [action occurs], then [expected failure handling].
- [ ] **AC-3:** Existing functionality in [related module] remains unaffected.

## 3. Technical Plan
- **Data / Schema Changes:** [Tables, columns, migrations, or "None"]
- **Interfaces / Contracts:** [Endpoints, function signatures, CLI flags, or UI routes]
- **Files to Create / Modify:**
  - `path/to/file_a.ext` — [Purpose of change]
  - `path/to/file_b.ext` — [Purpose of change]
- **Risks & Edge Cases:**
  - [e.g., Empty payloads, concurrency, rollback strategy]

## 4. Implementation Tasks
Execute in order after `Status` is set to `APPROVED`:
- [ ] **T1:** [Smallest logical step, e.g., Add schema/model definition]
- [ ] **T2:** [Core logic implementation]
- [ ] **T3:** [Wire up route/UI/CLI interface]
- [ ] **T4:** [Add or update verification tests/checks]

## 5. Verification Evidence
*Filled out during Phase 3 before marking complete:*
- **Command Run:** `[exact command executed]`
- **Result:** `[Pass/Fail + brief summary of observed output proving AC-1 through AC-3]`