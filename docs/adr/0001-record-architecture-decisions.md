# ADR-0001: Record Architecture Decisions

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

This tool is shared with people who did not build it. They need to understand why it
works the way it does, so they can trust the results, compare them with other
approaches, and change it safely.

## Decision

Record significant decisions as numbered Architecture Decision Records (ADRs) in
`docs/adr/`, using the format in [`template.md`](template.md).

## Alternatives Considered

- **Explain decisions in the README.** The README would grow long, and the reasons
  behind decisions would get lost among the setup instructions.
- **Rely on commit messages.** These are hard for non-developers to find and read.

## Consequences

- Each significant change of direction needs a new ADR.
- Accepted ADRs are not rewritten. A later ADR supersedes an earlier one instead.
