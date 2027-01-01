---
type: 'Task Contract'
title: 'Mantener el índice de Pages bajo el límite del runtime'
description: 'Compacta solo secciones largas de pruebas en el índice BM25 y publica íntegros todos los conceptos.'
tags: ['pages', 'memory', 'regression']
task: pages-memory-snapshot-budget
intent: 'El snapshot de Pages debe respetar el límite fijo de 4 MiB sin perder conceptos ni cambiar sus páginas públicas.'
target: site/build.py
language: python
signature: 'def compact_contract_test_section(text: str) -> str:'
test_command: 'python -m unittest tests/test_pages_memory_budget.py'
test_runner: python-unittest
test_scope: infrastructure
test_timeout: 120
tests: tests/test_pages_memory_budget.py
tests_sha256: 'cc5a5f61ec4328fa1fe0ca0b4665af888ee793493ff72b08729e27537b51d3b4'
oracle_files: ['tests/test_pages_memory_budget.py', 'tests/__init__.py']
budget:
  cyclomatic_max: 13
  nesting_max: 4
  params_max: 5
touch_only: ['site/build.py', 'knowledge/contracts/pages-memory-budget.md', 'knowledge/index.md']
deps_allowed: ['stdlib', 'Node.js', '@rckflr/llms-skills@0.4.1']
forbids: ['raising the publisher cap', 'dropping concepts', 'truncating public concept pages', 'llm']
---

## Intent

Keep the pinned Pages publisher and its runtime cap unchanged while reducing repetitive task-contract test prose only in the search index. The full concept pages remain the canonical source.

## Interface

Before running llms-skills memory knowledge, temporarily compact each long Tests section in a Task Contract to a bounded preview. Restore the exact public Markdown bytes in a finally path before publishing and validating the Pages artifact.

## Invariants

- Keep every Markdown concept, frontmatter field, title, description, heading and non-test section in the indexed bundle.
- Compact only the body of a Task Contract Tests section; preserve a short preview and a clear pointer to the full concept.
- Restore every changed source file byte-for-byte even if the publisher raises.
- Keep @rckflr/llms-skills@0.4.1 and its 4,194,304-byte runtime limit.
- Keep get_concept mappings pointed at the full public /knowledge/ files.

## Examples

- Long test instructions have a concise indexed preview; get_concept still fetches the complete markdown.
- A normal concept or short test section passes through unchanged.
- A publisher failure restores all public source files before the build exits.

## Tests

The regression uses the real pinned Node publisher against the tracked knowledge corpus, verifies the snapshot stays under the fixed cap and confirms every source file is restored byte-for-byte. A fixture checks scope and preview behavior.

## Do / Don't

- DO retain full public concepts and metadata while compacting only long test prose in the search index.
- DON'T increase the runtime cap, omit concepts, skip the Pages build, or alter the finalizer's truncation guard.

## Constraints

PARAR y reportar si el publisher fijado sigue excediendo el límite. No cambiar el pin, finalizer, workflows, runtime ni controles de acceso.
