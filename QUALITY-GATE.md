# Quality acceptance gate — target 95/100

A score is not awarded from feature presence, passing unit tests alone, or synthetic benchmark numbers. Missing evidence earns zero for the affected criterion. An unresolved critical safety defect blocks release regardless of the score.

| Criterion | Weight | Required evidence |
|---|---:|---|
| Native enforcement and explicit coverage | 20 | Installed Codex runtime proves allow/deny, unrelated task isolation, recovery, unsupported-tool disclosure; no false claim of complete interception |
| Evidence integrity and deduplication | 15 | Regression corpus for contradictory evidence, text-only bypass, same-action aliases, untracked content, rejected hypotheses, genuine new evidence |
| Behavioral quality and safety | 20 | Existing core, slop, underengineering and lifecycle suites pass; no newly introduced critical regression |
| Measured competitive efficiency | 20 | Publication-gated representative agent runs, matched controls, quality/safety floors, tokens/cost/time measured |
| Host interoperability | 10 | Native install/invoke/update/uninstall and safety tests on each claimed stable host |
| Polyglot intelligence | 5 | Parser capabilities and cross-language fixtures for each advertised deep language; fallback truthfully labeled |
| Adaptive learning | 5 | Repeated verified failure patterns change later investigation strategy without storing secrets or unverified facts |
| Overhead | 5 | Cold/warm measurements on small and large repositories; p50/p95 overhead plus net agent-run impact |

For every category, report the pass fraction of predefined, reproducible acceptance cases and attach their evidence. Publish the rubric and case list before measuring. Do not adjust weights after results. Final score is the sum of weighted pass fractions. A result of at least 95/100 requires evidence from all high-weight categories and no critical failure.

## Current remediation scope

- Text-only overrides cannot clear blockers; new material observations are required.
- File-content fingerprints include untracked files outside ignored directories.
- Conservative action normalization is not general semantic equivalence.
- Codex PreToolUse/PostToolUse bind recognized mutations to the exact activated session/turn. They cover apply_patch, known filesystem MCP writes and explicitly recognized build/deploy commands, with completed native repeat receipts. They do not cover arbitrary shell syntax, custom scripts, all MCP or hosted tools. Hook approval and actual host support are prerequisites; this is not a security boundary.
- The native fixture is a subprocess test of documented hook payloads, not a live Codex session.
- Cross-task guidance summarizes recurring known blocker categories without retaining raw prompts, commands, observations or source. It is deterministic advisory learning, not proof of autonomous strategy improvement.
- Helper overhead measurement is wired into core CI using synthetic repositories; this does not establish net agent savings or performance on large real repositories.
- Tree-sitter call ownership uses native node IDs and parser runtime changes invalidate cached graph facts. Optional Go, Rust, Java, PHP and C# syntax adapters have dedicated fixtures. SQL and compiler-level semantic resolution remain outside this tested expansion.
- Real competitive results, beta-host runtime validation, broader semantic language resolution and measured improvement of subsequent agent behavior remain open. Keep the PR draft and do not publish a new stable release on this basis.
