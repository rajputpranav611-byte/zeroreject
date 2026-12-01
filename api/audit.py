from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))
DEFAULT_AUDIT_DB = Path(
    os.environ.get("ZERO_REJECT_AUDIT_DB", "zeroreject_audit.sqlite3")
)
_AADHAAR_PATTERN = re.compile(r"(?<!\d)(?:\d[\s-]?){11}\d(?!\d)")
_AADHAAR_KEY_PATTERN = re.compile(r"aadhaar", re.IGNORECASE)


def mask_aadhaar(value: str | None) -> str | None:
    if value is None:
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) < 4:
        return "XXXX-XXXX-XXXX"
    return f"XXXX-XXXX-{digits[-4:]}"


def _mask_text(value: str) -> str:
    return _AADHAAR_PATTERN.sub(lambda match: mask_aadhaar(match.group(0)) or "", value)


def sanitize_for_audit(value: Any, key: str | None = None) -> Any:
    if key is not None and _AADHAAR_KEY_PATTERN.search(key):
        if isinstance(value, str):
            return mask_aadhaar(value)
        if isinstance(value, (int, float)):
            return mask_aadhaar(str(value))
    if isinstance(value, dict):
        return {
            str(item_key): sanitize_for_audit(item_value, str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [sanitize_for_audit(item) for item in value]
    if isinstance(value, str):
        return _mask_text(value)
    return value


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            step TEXT NOT NULL,
            summary TEXT NOT NULL,
            output_json TEXT NOT NULL,
            rule_ids_json TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS audit_log_no_update
        BEFORE UPDATE ON audit_log
        BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END
        """
    )
    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
        BEFORE DELETE ON audit_log
        BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END
        """
    )
    return connection


def append_audit(
    step: str,
    summary: str,
    output: Any,
    rule_ids: list[str] | None = None,
    db_path: Path = DEFAULT_AUDIT_DB,
) -> int:
    sanitized_output = sanitize_for_audit(output)
    sanitized_summary = _mask_text(summary)
    with closing(_connect(db_path)) as connection:
        cursor = connection.execute(
            """
            INSERT INTO audit_log (timestamp, step, summary, output_json, rule_ids_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                datetime.now(timezone.utc).isoformat(),
                step,
                sanitized_summary,
                json.dumps(sanitized_output, ensure_ascii=False, default=str),
                json.dumps(rule_ids or []),
            ),
        )
        connection.commit()
        return int(cursor.lastrowid)
