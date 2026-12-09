"""Project the two pinned public Board receipts without querying the bank."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat


SOURCE = "https://github.com/MauricioPerera/KDD/blob/8766a14e6fef08a465a607346fb58703ee5291b0/"
DIRECTORY = Path("docs/reports/task-006-board-recovery")
TASK_ID = "TASK-006"
TESTED_COMMIT = "4d9e582711556bd2d4f493412c8bcbddd79c98e1"
RECEIPTS = (
    ("ubuntu", "806b37f5e46dbc10914a13b8ef8109f6cf8b935c9655ec2513224e600acf6092"),
    ("windows", "9049a074d33ec0fcf8e60c0c82de736e58fb260b61f0ee9efaec9852b4c805f8"),
)
MAX_RECEIPT_BYTES = 32 * 1024
SHA256 = re.compile(r"[0-9a-f]{64}")


def _regular_receipt(root, relative):
    path = root
    for part in relative.parts[:-1]:
        path /= part
        if not _plain_mode(path.lstat(), stat.S_ISDIR):
            raise ValueError("linked or non-directory receipt parent")
    path /= relative.name
    if not _plain_mode(path.lstat(), stat.S_ISREG):
        raise ValueError("linked or non-regular receipt")
    return path


def _plain_mode(info, predicate):
    reparse_point = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    return predicate(info.st_mode) and not reparse_point


def _read_receipt(root, relative, digest):
    path = _regular_receipt(root, relative)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if not _plain_mode(os.fstat(stream.fileno()), stat.S_ISREG):
            raise ValueError("non-regular receipt")
        raw = stream.read(MAX_RECEIPT_BYTES + 1)
    if len(raw) > MAX_RECEIPT_BYTES or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("receipt SHA-256 mismatch")
    return json.loads(raw)


def _receipt_identity(receipt):
    if (receipt["schema_version"], receipt["task_id"], receipt["exit_code"],
            receipt["tested_commit"], receipt["passed_tests"]) != (2, TASK_ID, 0, TESTED_COMMIT, 7):
        raise ValueError("receipt does not describe the expected successful task")
    matrix = receipt["acceptance"]
    if (matrix["tested_commit"], matrix["approved_ref"]) != (TESTED_COMMIT, receipt["approved_ref"]):
        raise ValueError("acceptance and task identities differ")
    return (receipt["approved_ref"], receipt["contract_sha256"], receipt["oracle_sha256"],
            receipt["command"], matrix["policy_sha256"])


def _project_check(check):
    entries = check["passes"]
    if len(entries) != 2:
        raise ValueError("each obligation requires two passes")
    passes = []
    for iteration, entry in enumerate(entries, 1):
        executed = entry["executed"]
        digest = entry["case_ids_sha256"]
        if entry["iteration"] != iteration or type(executed) is not int or executed < 1:
            raise ValueError("invalid obligation pass")
        if not SHA256.fullmatch(digest):
            raise ValueError("invalid case inventory digest")
        passes.append({"iteration": iteration, "executed": executed, "case_ids_sha256": digest})
    first, second = passes
    if (first["executed"], first["case_ids_sha256"]) != (second["executed"], second["case_ids_sha256"]):
        raise ValueError("inventory differs between passes")
    return {"contract": check["contract"], "obligation": check["obligation"], "passes": passes}


def _project_platform(receipt, platform, relative, digest):
    checks = [_project_check(check) for check in receipt["acceptance"]["checks"]]
    contracts = {check["contract"] for check in checks}
    obligations = {(check["contract"], check["obligation"]) for check in checks}
    counts = [sum(check["passes"][index]["executed"] for check in checks) for index in (0, 1)]
    if (len(checks), len(contracts), len(obligations), counts) != (42, 7, 42, [245, 245]):
        raise ValueError("wrong historical acceptance inventory")
    return {
        "platform": platform,
        "receipt_sha256": digest,
        "source_url": SOURCE + relative.as_posix(),
        "oracle_passed_tests": receipt["passed_tests"],
        "obligations": len(checks),
        "passes": [{"iteration": i, "executed_by_obligation": total} for i, total in enumerate(counts, 1)],
        "checks": checks,
    }


def load_catalog(bundle_root: Path) -> dict:
    """Verify both immutable inputs before returning any public evidence."""
    identities, platforms = [], []
    try:
        for platform, digest in RECEIPTS:
            relative = DIRECTORY / (platform + "-receipt.json")
            receipt = _read_receipt(bundle_root, relative, digest)
            identities.append(_receipt_identity(receipt))
            platforms.append(_project_platform(receipt, platform, relative, digest))
    except (KeyError, OSError, TypeError, ValueError) as error:
        raise ValueError("invalid public TASK-006 receipt") from error
    if identities[0] != identities[1] or platforms[0]["checks"] != platforms[1]["checks"]:
        raise ValueError("Ubuntu and Windows receipts disagree")
    approved, contract, oracle, command, policy = identities[0]
    return {
        "contract": {
            "task_id": TASK_ID,
            "contract_sha256": contract,
            "oracle_sha256": oracle,
            "oracle_command": command,
            "summary": ("Activar el ZIP del commit aceptado tras dos instalaciones limpias "
                        "y conservar el paquete activo si falla la comprobacion."),
            "source_url": SOURCE + "docs/reports/KDD-BANCO-REGRESIONES-LECCIONES.md",
        },
        "evidence": {
            "task_id": TASK_ID,
            "tested_commit": TESTED_COMMIT,
            "recorded_approved_ref": approved,
            "policy_sha256": policy,
            "platforms": platforms,
        },
    }
