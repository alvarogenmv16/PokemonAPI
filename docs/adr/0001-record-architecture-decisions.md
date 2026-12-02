# 0001. Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-02
- **Stage:** 0
- **Book chapter:** 3 (Designing Good Data Architecture)

## Context

This is a learning project. Its main goal is that I can explain every decision without AI: what I chose, why, and why it is better than the alternatives for this project.

Decisions will be discussed in many places (chat sessions, notebooks, commit messages) over about seven weeks. Without a fixed place and format, the reasons behind a decision get lost, and later I can only see *what* was done, not *why*. Chapter 3 recommends documenting architecture decisions and their trade-offs so they can be reviewed and, if needed, reversed deliberately.

The project rules already require architecture decisions to be stored in `docs/adr/`. This ADR decides the format.

## Decision drivers

1. **Forces me to compare alternatives**, because that is the core of what I want to learn.
2. **Low overhead:** writing a record should take minutes, not hours, or I will stop doing it.
3. **Lives with the code:** versioned in git, readable on GitHub, no extra tools.
4. **Widely used:** a format I can reuse in real projects.

## Considered options

### Option 1: no formal record

Decisions stay in commit messages, chat history and my memory.

- **Pros:** zero overhead.
- **Cons:** reasons get lost; alternatives are never written down; impossible to review a decision later. Fails drivers 1 and 3.

### Option 2: Nygard format

The original ADR format (Michael Nygard, 2011): Title, Status, Context, Decision, Consequences.

- **Pros:** very short and the best known (driver 4); low overhead (driver 2).
- **Cons:** alternatives are not a required section, so it is easy to record only the chosen option. Weak on driver 1.

### Option 3: MADR (Markdown Architectural Decision Records)

Extends Nygard with decision drivers and considered options, each with pros and cons.

- **Pros:** makes comparing options mandatory (driver 1); plain Markdown in the repo (driver 3); widely used (driver 4).
- **Cons:** longer to write than Nygard; the full template has optional sections that add overhead (driver 2).

### Option 4: Y-statements

A single structured sentence: "In the context of X, facing Y, we decided for Z to achieve W, accepting Q."

- **Pros:** the lowest overhead (driver 2).
- **Cons:** no room to describe options and their trade-offs (driver 1). Better as a summary than as a record.

## Decision

I choose **Option 3, a simplified MADR**, with the template in [template.md](template.md): Context, Decision drivers, Considered options, Decision, Consequences.

It is the only option that makes me write down the alternatives and judge them against explicit criteria, which is the main goal of the project (driver 1). To keep the overhead low (driver 2), the template drops MADR's optional sections. It adds one field, *If it goes wrong*, to make me think about how reversible each decision is (chapter 3).

Conventions:

- One file per decision in `docs/adr/`, named `NNNN-short-title.md`, numbered in order and never reused.
- An accepted ADR is not edited. If a decision changes, a new ADR supersedes it and the old one is marked *Superseded*.
- [README.md](README.md) keeps the index and the backlog of pending decisions.

## Consequences

- **Positive:** every architecture decision has its reasons and alternatives written down; I can review them before each stage's control questions; the history of the project's design is in git.
- **Negative:** each decision takes some extra time to write; there is a risk of writing ADRs for trivial choices. Rule of thumb: an ADR is needed when the decision is expensive to reverse or affects more than one stage.
- **If it goes wrong:** if the format proves too heavy, I will notice because decisions start being taken without an ADR. Reversing it is cheap: a new ADR can switch to a lighter format (e.g. Nygard) without touching the code.
