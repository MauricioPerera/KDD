"""Build the public KDD Pages bundle from a single tracked Git revision."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import importlib.util
import json
import http.server
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path


PUBLIC_PREFIXES = (
    "knowledge/",
    "docs/reports/",
    ".agents/skills/",
    "examples/quality-approval/",
    "examples/modelar-verification/",
)
PUBLIC_FILES = {".agents/AGENTS.md"}
STATIC_FILES = (
    "index.html", "support.html", "assets/kdd-logo.svg",
    "llms-skills.json", "knowledge/index.html",
    "knowledge/architecture/index.html", "knowledge/contracts/index.html",
    "knowledge/data_models/index.html",
)
RUN_URL = re.compile(r"https://github\.com/MauricioPerera/KDD/actions/runs/[0-9]+\Z")


def tracked_public_files(repo: Path) -> list[Path]:
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached"], cwd=repo
    ).decode("utf-8").split("\0")
    return [Path(name) for name in paths if name and
            (name in PUBLIC_FILES or name.startswith(PUBLIC_PREFIXES))]


def validate_public_sources(repo: Path, source_files: list[Path]) -> None:
    for rel in source_files:
        source = repo / rel
        if source.is_symlink() or not source.is_file() or repo not in source.resolve().parents:
            raise ValueError(f"Unsafe public source: {rel}")


def prefix_manifest(manifest: dict) -> dict:
    for item in manifest["published"]:
        for key in ("url", "tool_url"):
            if key in item:
                item[key] = "/KDD/" + item[key].removeprefix("/KDD/").lstrip("/")
    memory = manifest.get("memory", {})
    if "snapshot_url" in memory:
        memory["snapshot_url"] = "/KDD/" + memory["snapshot_url"].removeprefix("/KDD/").lstrip("/")
    return manifest


def update_landing(html: str, reports: int, gates: int, tests: int, ci_url: str) -> str:
    values = {"report-count": reports, "gate-count": gates, "test-count": tests}
    for element_id, count in values.items():
        pattern = rf'(<span class="n" id="{element_id}">)[^<]*(</span>)'
        html, changed = re.subn(pattern, rf'\g<1>{count}\g<2>', html)
        if changed != 1:
            raise ValueError(f"Missing unique landing count: {element_id}")
    pattern = r'(<a id="ci-evidence-link" href=")[^"]*(")'
    html, changed = re.subn(pattern, rf'\g<1>{ci_url}\g<2>', html)
    if changed != 1:
        raise ValueError("Missing unique CI evidence link")
    return html


def run_publisher(repo: Path, output: Path, *args: str) -> None:
    cli = repo / "site/node_modules/@rckflr/llms-skills/bin/llms-skills.mjs"
    if not cli.is_file():
        raise FileNotFoundError("Run npm ci in site/ before building Pages")
    subprocess.run(["node", str(cli), *args], cwd=output, check=True)


TEST_SECTION_PREVIEW_CHARS = 300


def compact_contract_test_section(text: str) -> str:
    """Keep the Pages search index concise while leaving the public concept intact."""
    frontmatter = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", text, re.DOTALL)
    if frontmatter is None or re.search(
        r"""(?m)^type:\s*['"]?Task Contract['"]?\s*$""", frontmatter.group(1)
    ) is None:
        return text
    body = text[frontmatter.end():]
    heading = re.search(r"(?im)^##[ \t]+Tests[ \t]*\r?$", body)
    if heading is None:
        return text
    section_start = heading.end()
    following = re.search(r"(?m)^##[ \t]+", body[section_start:])
    section_end = section_start + following.start() if following else len(body)
    section = body[section_start:section_end]
    if len(section) <= TEST_SECTION_PREVIEW_CHARS:
        return text
    preview = section[:TEST_SECTION_PREVIEW_CHARS]
    boundary = max(preview.rfind("\n"), preview.rfind(" "))
    if boundary > TEST_SECTION_PREVIEW_CHARS // 2:
        preview = preview[:boundary]
    newline = "\r\n" if "\r\n" in text else "\n"
    shortened = (preview.rstrip() + newline * 2 +
                 "[Full test details are available in the published concept.]" + newline * 2)
    return text[:frontmatter.end()] + body[:section_start] + shortened + body[section_end:]


@contextmanager
def compact_memory_test_sections(knowledge: Path):
    """Temporarily compact long contract test prose for the 4 MiB search index."""
    originals = {}
    try:
        for path in sorted(knowledge.rglob("*.md")):
            if path.is_symlink():
                raise ValueError(f"Unsafe knowledge source: {path}")
            original = path.read_bytes()
            source = original.decode("utf-8")
            compacted = compact_contract_test_section(source)
            if compacted != source:
                originals[path] = original
                path.write_text(compacted, encoding="utf-8", newline="")
        yield len(originals)
    finally:
        for path, original in originals.items():
            path.write_bytes(original)


def build_memory_index(repo: Path, output: Path) -> None:
    with compact_memory_test_sections(output / "knowledge"):
        run_publisher(repo, output, "memory", "knowledge")


def validate_under_prefix(repo: Path, output: Path) -> None:
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(output), **kwargs)

        def translate_path(self, path):
            if not path.startswith("/KDD/"):
                return str(output / "__invalid_prefix__")
            return super().translate_path(path.removeprefix("/KDD"))

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/KDD/llms.txt"
        run_publisher(repo, output, "validate", url, "--strict")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def build_pages(repo_root: str, output_dir: str, ci_run_url: str, *, ci_inventory=None) -> dict:
    """Build a fresh Pages artifact and return its evidence counts."""
    repo = Path(repo_root).resolve()
    output = Path(output_dir).resolve()
    if not RUN_URL.fullmatch(ci_run_url):
        raise ValueError("CI run URL must belong to MauricioPerera/KDD")
    if output.exists():
        raise FileExistsError(output)
    if output == repo or repo in output.parents:
        raise ValueError("Output must be separate from source")
    spec = importlib.util.spec_from_file_location('_pages_ci_inventory', Path(__file__).with_name('ci_inventory.py'))
    inventory = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inventory)
    discovered = inventory.inspect_inventory(str(repo), ci_run_url, ci_inventory)
    source_files = tracked_public_files(repo)
    validate_public_sources(repo, source_files)
    output.mkdir(parents=True)
    for rel in source_files:
        destination = output / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo / rel, destination)
    for name in STATIC_FILES:
        source = repo / "site" / name
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Missing or unsafe static source: {name}")
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    (output / ".nojekyll").write_text("", encoding="utf-8")

    sys.path.insert(0, str(repo))
    try:
        from scripts.mcp_gate_dispatch import LEVEL1_GATES
        gates = len(LEVEL1_GATES)
    finally:
        sys.path.pop(0)
    tests = discovered['tests']
    reports = len(list((output / "docs/reports").glob("CONTRACT-*-REPORT.md")))
    landing = output / "index.html"
    landing.write_text(update_landing(landing.read_text(encoding="utf-8"), reports, gates, tests, ci_run_url), encoding="utf-8")

    build_memory_index(repo, output)

    manifest = output / "llms-skills.json"
    manifest.write_text(json.dumps(prefix_manifest(json.loads(manifest.read_text(encoding="utf-8"))), indent=2) + "\n", encoding="utf-8")
    run_publisher(repo, output, "publish")
    run_publisher(repo, output, "publish", "--check")
    validate_under_prefix(repo, output)
    return {"reports": reports, "gates": gates, "tests": tests, "ci_run_url": ci_run_url, "output": str(output),
            "ids_sha256": discovered['ids_sha256'], "inventory_source": discovered['inventory_source']}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--ci-run-url", required=True)
    parser.add_argument("--ci-inventory-dir")
    parser.add_argument("--ci-run-attempt", type=int)
    parser.add_argument("--ci-trusted-runtime-ref")
    arguments = parser.parse_args()
    group = (arguments.ci_inventory_dir, arguments.ci_run_attempt, arguments.ci_trusted_runtime_ref)
    if any(value is not None for value in group) and any(value is None for value in group):
        parser.exit(1, "PAGES_CI_INVENTORY: all CI inventory arguments are required together\n")
    context = dict(directory=group[0], run_attempt=group[1], trusted_runtime_ref=group[2]) if group[0] is not None else None
    print(json.dumps(build_pages(str(Path(__file__).resolve().parent.parent), arguments.output,
                                arguments.ci_run_url, ci_inventory=context)))
