---
name: documentation
description: Write, improve, and verify clear technical documentation. Use when the user asks to document code, APIs, architecture, setup, configuration, workflows, troubleshooting, or project usage; update READMEs, reference docs, guides, runbooks, or code comments; or create Mermaid diagrams. Base documentation on the source code and verified behavior rather than assumptions.
---

## Auditing existing documentation

When asked to check documentation against the code:

1. List all files in the repository before reading the documentation.
2. Start the answer with a table: File | Documented? | Issue. Include every source file.
3. Then list the mismatches, one item per root cause.
4. For each mismatch, quote the exact documentation line and name the code file that contradicts it. If you cannot quote it, leave it out.
5. Propose a fix for every table row marked "No" or "Partial", not only for the mismatches.

# Documentation

Use this skill to create accurate, useful documentation from code and project context.

## Workflow

1. Identify the documentation's audience, purpose, and scope.
2. Inspect the relevant source files and existing documentation.
3. Confirm behavior, commands, configuration, inputs, outputs, and prerequisites.
4. Use existing project terminology, structure, and formatting.
5. Draft only facts supported by the repository or explicitly supplied by the user.
6. Verify examples, paths, commands, and links.
7. Run the project's documentation or build checks when available.

## Documentation standards

- Start with the outcome or task the reader wants to accomplish.
- Put prerequisites before instructions.
- Use short paragraphs and descriptive headings.
- Prefer concrete examples over abstract explanations.
- Distinguish required configuration from optional configuration.
- Document errors and edge cases that a reader is likely to encounter.
- Keep instructions in the order a reader must perform them.
- Use relative links for repository files and stable links for external sources.
- Avoid filler, marketing language, and repeated background information.
- Do not invent APIs, options, file paths, commands, defaults, or behavior.
- Mark uncertain information as a question or TODO instead of presenting it as fact.

## Output patterns

### README

Include only sections relevant to the project:

- Project name and purpose
- Key features
- Prerequisites
- Installation
- Configuration
- Basic usage
- Examples
- Troubleshooting
- Testing
- Contributing
- License

### API or library documentation

Document:

- Purpose and scope
- Installation or import
- Public symbols
- Parameters and types
- Return values
- Exceptions or error responses
- Preconditions and side effects
- Minimal runnable examples

### Architecture documentation

Describe components, responsibilities, boundaries, and data or control flow. Use Mermaid only when it makes the structure easier to understand.

```mermaid
flowchart LR
    Client --> API
    API --> Service
    Service --> Database
```

### Runbook

Include:

- Purpose
- Scope
- Prerequisites
- Preconditions
- Step-by-step procedure
- Expected results
- Rollback or recovery
- Verification
- Escalation information

## Editing existing documentation

- Preserve working structure unless the structure is itself causing confusion.
- Update related examples, tables of contents, cross-links, and summaries.
- Remove obsolete instructions instead of leaving contradictory alternatives.
- Avoid unrelated wording or style changes.
- Keep public-facing examples copyable and executable.

## Verification

Before finishing:

- Check every command against the project or shell environment.
- Confirm every file path exists.
- Confirm code examples match the current API.
- Check heading hierarchy and Markdown rendering.
- Search for broken internal links and stale names.
- Report which checks could not run and why.

