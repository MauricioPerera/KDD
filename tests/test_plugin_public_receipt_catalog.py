"""Integrations against the full, published Board receipt blobs."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RECEIPTS = Path("docs/reports/task-006-board-recovery")
KDD_SOURCE = "https://github.com/MauricioPerera/KDD/blob/8766a14e6fef08a465a607346fb58703ee5291b0/"
TESTED = "4d9e582711556bd2d4f493412c8bcbddd79c98e1"
BASELINE = "ef416b5d264d6ad480df55fa6b5f9c56611a3516"
DIGESTS = {
    "ubuntu": "806b37f5e46dbc10914a13b8ef8109f6cf8b935c9655ec2513224e600acf6092",
    "windows": "9049a074d33ec0fcf8e60c0c82de736e58fb260b61f0ee9efaec9852b4c805f8",
}


def load_catalog(root):
    target = ROOT / "examples/plugin-remote-mcp/catalog.py"
    spec = importlib.util.spec_from_file_location("plugin_public_catalog", target)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.load_catalog(root)


class TestPluginPublicReceiptCatalog(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.bundle = Path(directory.name)
        shutil.copytree(ROOT / RECEIPTS, self.bundle / RECEIPTS)

    def receipt(self, platform):
        return self.bundle / RECEIPTS / (platform + "-receipt.json")

    def test_published_blobs_are_complete_and_share_the_same_inventory(self):
        inventories = []
        for platform, digest in DIGESTS.items():
            raw = self.receipt(platform).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            receipt = json.loads(raw)
            self.assertEqual(receipt["task_id"], "TASK-006")
            self.assertEqual(receipt["tested_commit"], TESTED)
            self.assertEqual(receipt["approved_ref"], BASELINE)
            checks = receipt["acceptance"]["checks"]
            self.assertEqual(len(checks), 42)
            self.assertEqual(len({check["contract"] for check in checks}), 7)
            for index in range(2):
                inventory = {
                    (check["contract"], check["obligation"]): (
                        check["passes"][index]["executed"],
                        check["passes"][index]["case_ids_sha256"],
                    )
                    for check in checks
                }
                self.assertEqual(len(inventory), 42)
                self.assertEqual(sum(count for count, _ in inventory.values()), 245)
                inventories.append(inventory)
        self.assertEqual(inventories, [inventories[0]] * 4)

    def test_contract_facts_match_the_versioned_receipt(self):
        catalog = load_catalog(self.bundle)
        self.assertEqual(set(catalog), {"contract", "evidence"})
        result = catalog["contract"]
        raw = json.loads(self.receipt("ubuntu").read_bytes())
        self.assertEqual(set(result), {
            "task_id", "contract_sha256", "oracle_sha256", "oracle_command", "summary",
            "source_url",
        })
        self.assertEqual(result["task_id"], "TASK-006")
        self.assertEqual(result["contract_sha256"], raw["contract_sha256"])
        self.assertEqual(result["oracle_sha256"], raw["oracle_sha256"])
        self.assertEqual(result["oracle_command"], raw["command"])
        self.assertEqual(result["source_url"], KDD_SOURCE + "docs/reports/KDD-BANCO-REGRESIONES-LECCIONES.md")
        self.assertEqual(result["summary"],
                         "Activar el ZIP del commit aceptado tras dos instalaciones limpias "
                         "y conservar el paquete activo si falla la comprobacion.")

    def test_evidence_projects_every_obligation_and_both_passes(self):
        catalog = load_catalog(self.bundle)
        self.assertEqual(set(catalog), {"contract", "evidence"})
        result = catalog["evidence"]
        self.assertEqual(set(result), {
            "task_id", "tested_commit", "recorded_approved_ref", "policy_sha256", "platforms",
        })
        self.assertEqual(result["task_id"], "TASK-006")
        self.assertEqual(result["tested_commit"], TESTED)
        self.assertEqual(result["recorded_approved_ref"], BASELINE)
        self.assertEqual([row["platform"] for row in result["platforms"]], list(DIGESTS))
        for row in result["platforms"]:
            platform = row["platform"]
            receipt = json.loads(self.receipt(platform).read_bytes())
            self.assertEqual(set(row), {
                "platform", "receipt_sha256", "source_url", "oracle_passed_tests",
                "obligations", "passes", "checks",
            })
            self.assertEqual(row["receipt_sha256"], DIGESTS[platform])
            self.assertEqual(row["source_url"], KDD_SOURCE + (RECEIPTS / self.receipt(platform).name).as_posix())
            self.assertEqual(result["policy_sha256"], receipt["acceptance"]["policy_sha256"])
            self.assertEqual(row["oracle_passed_tests"], 7)
            self.assertEqual(row["obligations"], 42)
            self.assertEqual(row["passes"], [
                {"iteration": 1, "executed_by_obligation": 245},
                {"iteration": 2, "executed_by_obligation": 245},
            ])
            expected = [
                {
                    "contract": check["contract"],
                    "obligation": check["obligation"],
                    "passes": [
                        {key: entry[key] for key in ("iteration", "executed", "case_ids_sha256")}
                        for entry in check["passes"]
                    ],
                }
                for check in receipt["acceptance"]["checks"]
            ]
            self.assertEqual(row["checks"], expected)

    def test_missing_receipt_rejects_the_catalog(self):
        self.receipt("windows").unlink()
        with self.assertRaises(ValueError):
            load_catalog(self.bundle)

    def test_modified_bytes_reject_even_when_json_is_equivalent(self):
        path = self.receipt("ubuntu")
        path.write_bytes(path.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            load_catalog(self.bundle)

    def test_swapped_platform_receipt_rejects_the_catalog(self):
        shutil.copyfile(self.receipt("ubuntu"), self.receipt("windows"))
        with self.assertRaises(ValueError):
            load_catalog(self.bundle)

    def test_directory_in_place_of_receipt_rejects_catalog(self):
        path = self.receipt("ubuntu")
        path.unlink()
        path.mkdir()
        with self.assertRaises(ValueError):
            load_catalog(self.bundle)

    def test_linked_parent_with_original_bytes_rejects_catalog(self):
        source = self.bundle / RECEIPTS
        relocated = source.rename(source.with_name("different-directory"))
        if os.name == "nt":
            root = Path(os.environ["SystemRoot"])
            powershell = root / "System32/WindowsPowerShell/v1.0/powershell.exe"
            subprocess.run(
                [str(powershell), "-NoProfile", "-NonInteractive", "-Command",
                 "New-Item -ItemType Junction -Path $env:KDD_TEST_LINK -Target $env:KDD_TEST_TARGET"],
                env={**os.environ, "KDD_TEST_LINK": str(source), "KDD_TEST_TARGET": str(relocated)},
                check=True, capture_output=True, timeout=10,
            )
        else:
            source.symlink_to(relocated, target_is_directory=True)
        self.assertEqual(hashlib.sha256(self.receipt("ubuntu").read_bytes()).hexdigest(), DIGESTS["ubuntu"])
        with self.assertRaises(ValueError):
            load_catalog(self.bundle)

    def test_linked_receipt_with_original_bytes_rejects_catalog(self):
        receipt = self.receipt("ubuntu")
        relocated = receipt.rename(receipt.with_name("other-receipt.json"))
        receipt.symlink_to(relocated)
        self.assertTrue(receipt.is_symlink())
        self.assertEqual(hashlib.sha256(receipt.read_bytes()).hexdigest(), DIGESTS["ubuntu"])
        with self.assertRaises(ValueError):
            load_catalog(self.bundle)
