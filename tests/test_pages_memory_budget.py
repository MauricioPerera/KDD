"""Keep the Pages search snapshot under the runtime cap without truncating public concepts."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "site/build.py"
spec = importlib.util.spec_from_file_location("kdd_pages_build", BUILD)
pages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pages)
CLI = ROOT / "site/node_modules/@rckflr/llms-skills/bin/llms-skills.mjs"
SNAPSHOT_LIMIT = 4_194_304


class PagesMemoryBudget(unittest.TestCase):
    def test_only_task_contract_test_sections_are_compacted(self):
        full = (
            "---\n"
            "type: 'Task Contract'\n"
            "title: 'Fixture'\n"
            "---\n"
            "## Intent\n\nKeep this content.\n\n"
            "## Tests\n\n" + "test instructions " * 60 +
            "\n## Constraints\n\nKeep this section too.\n"
        )
        indexed = pages.compact_contract_test_section(full)
        self.assertIn("type: 'Task Contract'", indexed)
        self.assertIn("## Intent\n\nKeep this content.", indexed)
        self.assertIn("[Full test details are available in the published concept.]", indexed)
        self.assertIn("## Constraints\n\nKeep this section too.", indexed)
        self.assertLess(len(indexed), len(full))
        double_quoted = full.replace("type: 'Task Contract'", 'type: "Task Contract"', 1)
        self.assertIn(
            "[Full test details are available in the published concept.]",
            pages.compact_contract_test_section(double_quoted),
        )
        ordinary = full.replace("Task Contract", "Concept", 1)
        self.assertEqual(pages.compact_contract_test_section(ordinary), ordinary)

    def test_restores_public_markdown_when_publisher_raises(self):
        content = ("---\ntype: 'Task Contract'\n---\n## Tests\n\n" +
                   "long test details " * 60 + "\n## Constraints\n\nKeep constraints.\n")
        with tempfile.TemporaryDirectory(prefix="kdd-pages-restore-") as directory:
            knowledge = Path(directory) / "knowledge"
            knowledge.mkdir()
            concept = knowledge / "fixture.md"
            original = content.encode("utf-8")
            concept.write_bytes(original)
            with self.assertRaisesRegex(RuntimeError, "publisher failed"):
                with pages.compact_memory_test_sections(knowledge):
                    self.assertNotEqual(concept.read_bytes(), original)
                    raise RuntimeError("publisher failed")
            self.assertEqual(concept.read_bytes(), original)

    def test_real_index_fits_the_runtime_cap_and_restores_full_concepts(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node.js is required by the Pages publisher contract")
        self.assertTrue(CLI.is_file(), "Install site/package-lock.json before running this contract")
        with tempfile.TemporaryDirectory(prefix="kdd-pages-memory-budget-") as directory:
            root = Path(directory)
            knowledge = root / "knowledge"
            shutil.copytree(ROOT / "knowledge", knowledge)
            original_files = {
                path.relative_to(knowledge): path.read_bytes()
                for path in knowledge.rglob("*.md")
            }
            with pages.compact_memory_test_sections(knowledge) as changed:
                self.assertGreater(changed, 0)
                result = subprocess.run(
                    [node, str(CLI), "memory", "knowledge", "--root", str(root)],
                    cwd=root, capture_output=True, text=True, timeout=90,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                snapshot = root / "skills-index.snapshot"
                self.assertTrue(snapshot.is_file())
                self.assertLessEqual(snapshot.stat().st_size, SNAPSHOT_LIMIT)
                mapping = (root / "skills/get_concept/tool.js").read_text(encoding="utf-8")
                encoded = mapping.split("var CONCEPTS = ", 1)[1].split(";", 1)[0]
                concepts = json.loads(encoded)
                self.assertIn("contracts/pages-memory-budget.md", concepts)
                self.assertIn("contracts/ci-windows-board-routing.md", concepts)
            for relative, content in original_files.items():
                self.assertEqual((knowledge / relative).read_bytes(), content, str(relative))


if __name__ == "__main__":
    unittest.main()
