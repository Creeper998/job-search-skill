#!/usr/bin/env python3
"""Private batch manifest and transaction-safe receipt ledger. Never sends messages."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile

REPO = Path(__file__).resolve().parents[3]
REQUIRED = ("job_id", "company", "role", "link", "channel", "account", "recipient", "subject", "body")
STATUSES = ("sent", "failed", "uncertain")


def private(path, base=None):
    p = Path(path).expanduser()
    if base and not p.is_absolute():
        p = base / p
    p = p.resolve()
    if p.is_relative_to(REPO):
        raise ValueError("candidate files and records must be outside the skill repository")
    return p


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    os.replace(tmp, path)


def validate_rows(rows, directory, *, locked=False):
    if not isinstance(rows, list) or not rows:
        raise ValueError("batch must be a nonempty list")
    keys = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each row must be an object")
        if any(not isinstance(row.get(k), str) or not row[k].strip() for k in REQUIRED):
            raise ValueError("missing required job or message fields")
        kind = row.get("kind", "application")
        if kind not in ("application", "inquiry"):
            raise ValueError("invalid kind")
        row["kind"] = kind
        key = (row["job_id"].strip().casefold(), kind)
        if key in keys:
            raise ValueError("duplicate job in batch")
        keys.add(key)
        if type(row.get("score")) is not int or not 0 <= row["score"] <= 10:
            raise ValueError("score must be an integer from 0 to 10")
        if type(row.get("hard_requirements_met")) is not bool:
            raise ValueError("hard_requirements_met must be boolean")
        path = row.get("attachment")
        if kind == "inquiry":
            if path:
                raise ValueError("inquiry cannot include a resume")
            continue
        if not isinstance(path, str) or not path:
            raise ValueError("application requires its actual PDF")
        pdf = private(path, directory)
        if not pdf.is_file() or pdf.suffix.lower() != ".pdf" or any(x in pdf.name.lower() for x in (".internal", ".zh-ref")):
            raise ValueError("invalid or internal-only attachment")
        raw = pdf.read_bytes()
        if not raw.startswith(b"%PDF-"):
            raise ValueError("attachment is not a PDF")
        sha = hashlib.sha256(raw).hexdigest()
        if locked and (row.get("sha256") != sha or row.get("attachment") != str(pdf)):
            raise ValueError("attachment changed since review")
        row["attachment"] = str(pdf)
        row["sha256"] = sha
    return rows


def review(batch, out):
    rows = validate_rows(load(batch), batch.parent)
    envelope = {"rows": rows, "digest": digest(rows)}
    save(out, envelope)
    return envelope


def verify(path, approved):
    envelope = load(path)
    rows = envelope["rows"]
    if envelope["digest"] != approved or digest(rows) != approved:
        raise ValueError("batch changed or approval digest mismatched; re-review")
    validate_rows(rows, path.parent, locked=True)
    if digest(rows) != approved:
        raise ValueError("batch changed during validation")
    return rows


def db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    os.chmod(path, 0o600)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS deliveries(
        job_id TEXT NOT NULL, kind TEXT NOT NULL, account TEXT NOT NULL,
        recipient TEXT NOT NULL, company TEXT NOT NULL, role TEXT NOT NULL, link TEXT NOT NULL,
        batch_digest TEXT NOT NULL, state TEXT NOT NULL, receipt TEXT, reserved_at TEXT NOT NULL,
        updated_at TEXT NOT NULL, PRIMARY KEY(job_id,kind))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS attempts(
        job_id TEXT NOT NULL, kind TEXT NOT NULL, account TEXT NOT NULL, reserved_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS followups(
        job_id TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
        evidence TEXT NOT NULL, updated_at TEXT NOT NULL)""")
    conn.commit()
    return conn


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def reserve(conn, row, approval, limit, automatic=False):
    key = (row["job_id"].strip().casefold(), row["kind"])
    now = stamp()
    if automatic and (row["score"] < 8 or not row["hard_requirements_met"]
                      or row["channel"] != "email" or row["kind"] != "application"
                      or limit > 5):
        raise ValueError("outside automatic mode guardrails")
    if limit < 1:
        raise ValueError("daily limit must be positive")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT state FROM deliveries WHERE job_id=? AND kind=?", key).fetchone()
        if existing and existing["state"] != "retry-approved":
            raise ValueError(f"duplicate or unresolved attempt: {existing['state']}")
        n = conn.execute("SELECT count(*) FROM attempts WHERE substr(reserved_at,1,10)=?", (now[:10],)).fetchone()[0]
        if n >= limit:
            raise ValueError("daily limit reached")
        conn.execute("""INSERT INTO deliveries VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(job_id,kind) DO UPDATE SET account=excluded.account,recipient=excluded.recipient,
            batch_digest=excluded.batch_digest,state=excluded.state,receipt=NULL,
            reserved_at=excluded.reserved_at,updated_at=excluded.updated_at""",
            (*key, row["account"], row["recipient"], row["company"], row["role"], row["link"],
             approval, "reserved", None, now, now))
        conn.execute("INSERT INTO attempts VALUES(?,?,?,?)", (*key, row["account"], now))


def record(conn, job_id, kind, status, receipt):
    if not receipt.strip():
        raise ValueError("record requires actual channel evidence")
    key = (job_id.strip().casefold(), kind)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT state,receipt FROM deliveries WHERE job_id=? AND kind=?", key).fetchone()
        if not row or row["state"] not in ("reserved", "uncertain"):
            if row and row["state"] == status and row["receipt"] == receipt:
                return
            raise ValueError("no unresolved reservation to record")
        conn.execute("UPDATE deliveries SET state=?,receipt=?,updated_at=? WHERE job_id=? AND kind=?",
                     (status, receipt, stamp(), *key))


def retry(conn, job_id, kind, evidence):
    if not evidence.strip():
        raise ValueError("retry requires verified non-delivery and explicit user approval")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute("""UPDATE deliveries SET state='retry-approved',receipt=?,updated_at=?
            WHERE job_id=? AND kind=? AND state IN ('failed','uncertain','reserved')""",
            (evidence, stamp(), job_id.strip().casefold(), kind))
        if cur.rowcount != 1:
            raise ValueError("no failed or unresolved attempt eligible for retry")


def followup(conn, job_id, kind, status, evidence):
    if not evidence.strip():
        raise ValueError("follow-up requires evidence")
    key = (job_id.strip().casefold(), kind)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT state FROM deliveries WHERE job_id=? AND kind=?", key).fetchone()
        if not row or row["state"] != "sent":
            raise ValueError("no confirmed delivery for follow-up")
        conn.execute("INSERT INTO followups VALUES(?,?,?,?,?)", (*key, status, evidence, stamp()))


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="command", required=True)
    r = s.add_parser("review")
    r.add_argument("batch")
    r.add_argument("--out", required=True)
    for name in ("verify", "reserve"):
        r = s.add_parser(name)
        r.add_argument("review")
        r.add_argument("--approved", required=True)
        if name == "reserve":
            r.add_argument("--ledger", required=True)
            r.add_argument("--row", required=True, type=int)
            r.add_argument("--daily-limit", required=True, type=int)
            r.add_argument("--automatic", action="store_true")
    for name in ("check", "list", "record", "retry", "followup"):
        r = s.add_parser(name)
        r.add_argument("ledger")
        if name == "check":
            r.add_argument("job_id")
        if name in ("record", "retry", "followup"):
            r.add_argument("--job-id", required=True)
            r.add_argument("--kind", choices=("application", "inquiry"), required=True)
            r.add_argument("--receipt", required=True)
        if name == "record":
            r.add_argument("--status", choices=STATUSES, required=True)
        if name == "followup":
            r.add_argument("--status", choices=("replied","interview","rejected","offer","withdrawn"), required=True)
    a = p.parse_args()
    try:
        if a.command == "review":
            envelope = review(private(a.batch), private(a.out))
            print(envelope["digest"])
        elif a.command in ("verify", "reserve"):
            rows = verify(private(a.review), a.approved)
            if a.command == "verify":
                print(f"verified {len(rows)} rows")
            else:
                if not 1 <= a.row <= len(rows):
                    raise ValueError("unknown row")
                with db(private(a.ledger)) as conn:
                    reserve(conn, rows[a.row - 1], a.approved, a.daily_limit, a.automatic)
                print("reserved, not sent")
        else:
            with db(private(a.ledger)) as conn:
                if a.command == "record":
                    record(conn, a.job_id, a.kind, a.status, a.receipt)
                elif a.command == "retry":
                    retry(conn, a.job_id, a.kind, a.receipt)
                elif a.command == "followup":
                    followup(conn, a.job_id, a.kind, a.status, a.receipt)
                else:
                    query = "SELECT * FROM deliveries"
                    args = ()
                    if a.command == "check":
                        query += " WHERE job_id=?"
                        args = (a.job_id.strip().casefold(),)
                    records = [dict(r) for r in conn.execute(query, args)]
                    for row in records:
                        row["followups"] = [dict(f) for f in conn.execute(
                            "SELECT status,evidence,updated_at FROM followups WHERE job_id=? AND kind=? ORDER BY rowid",
                            (row["job_id"], row["kind"]))]
                    print(json.dumps(records, ensure_ascii=False))
    except (ValueError, KeyError, OSError, sqlite3.Error) as exc:
        p.exit(1, f"blocked: {exc}\n")


if __name__ == "__main__":
    main()
