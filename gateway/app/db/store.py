import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


EVENT_PAGE_SIZE = 50
EVENT_FILTERS = """
    WHERE (:since IS NULL OR julianday(json_extract(payload,'$.timestamp')) >= julianday(:since))
      AND (:until IS NULL OR julianday(json_extract(payload,'$.timestamp')) <= julianday(:until))
      AND (:outcome IS NULL OR COALESCE(json_extract(payload,'$.command_result'),
                                       json_extract(payload,'$.decision')) = :outcome)
"""


def _missing_in_range(db, prefix, first, last):
    saved = 0
    # Board IDs use unpadded decimal sequences. Within each digit width, the
    # primary-key range search orders them numerically and skips absent IDs.
    for width in range(len(str(first)), len(str(last)) + 1):
        lower = max(first, 10 ** (width - 1))
        upper = min(last, 10 ** width - 1)
        saved += db.execute("""
            SELECT COUNT(*) FROM access_events
            WHERE id BETWEEN ? AND ? AND length(id) = ? AND event_type = 'ACCESS_EVENT'
        """, (f"{prefix}{lower}", f"{prefix}{upper}", len(prefix) + width)).fetchone()[0]
    return last - first + 1 - saved


class EventStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS gateway_pin (
                    slot INTEGER PRIMARY KEY CHECK(slot=1),
                    salt BLOB NOT NULL, verifier BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS access_events (
                    id TEXT PRIMARY KEY, timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS board_history_gaps (
                    device_id TEXT NOT NULL, journal_id TEXT NOT NULL,
                    first_seq TEXT NOT NULL, last_seq TEXT NOT NULL, missing TEXT NOT NULL,
                    PRIMARY KEY (device_id, journal_id, first_seq)
                );
                CREATE TABLE IF NOT EXISTS door_commands (
                    command_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
                    result TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS face_users (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, active INTEGER NOT NULL,
                    created_at TEXT NOT NULL, model TEXT NOT NULL, vectors TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS outbox (
                    id TEXT PRIMARY KEY, event_id TEXT NOT NULL UNIQUE,
                    payload TEXT NOT NULL, created_at TEXT NOT NULL,
                    synced_at TEXT, retry_count INTEGER NOT NULL DEFAULT 0
                );
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(outbox)")}
            if "cloud_ts" not in columns:
                db.execute("ALTER TABLE outbox ADD COLUMN cloud_ts INTEGER")
            db.execute("CREATE INDEX IF NOT EXISTS outbox_cloud_ts ON outbox(cloud_ts)")

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.execute("PRAGMA synchronous=FULL")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def gateway_pin(self):
        with self._connect() as db:
            return db.execute("SELECT salt, verifier FROM gateway_pin WHERE slot=1").fetchone()

    def set_gateway_pin(self, salt, verifier, *, first_only=False):
        with self._connect() as db:
            if first_only:
                return db.execute("INSERT OR IGNORE INTO gateway_pin VALUES (1, ?, ?)",
                                  (salt, verifier)).rowcount == 1
            db.execute("""
                INSERT INTO gateway_pin VALUES (1, ?, ?)
                ON CONFLICT(slot) DO UPDATE SET salt=excluded.salt, verifier=excluded.verifier
            """, (salt, verifier))
            return True

    def record(self, event_type: str, payload: dict) -> str:
        event_id = str(uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()
        event = {"event_id": event_id, "timestamp": timestamp, "event_type": event_type, **payload}
        serialized = json.dumps(event, ensure_ascii=False)
        with self._connect() as db:
            db.execute("INSERT INTO access_events VALUES (?, ?, ?, ?)",
                       (event_id, timestamp, event_type, serialized))
            # Outbox contains audit events, never commands to execute after reconnect.
            db.execute("INSERT INTO outbox (id, event_id, payload, created_at) VALUES (?, ?, ?, ?)",
                       (str(uuid4()), event_id, serialized, timestamp))
        return event_id

    def recent(self, limit: int = 50, *, since=None, until=None, outcome=None) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(f"""
                SELECT payload FROM access_events {EVENT_FILTERS}
                ORDER BY rowid DESC LIMIT :limit
            """, {"since": since, "until": until, "outcome": outcome, "limit": limit})
            return [json.loads(row[0]) for row in rows]

    def event_page(self, page: int, *, snapshot=None, since=None, until=None, outcome=None,
                   action=None, query=None, label_types=()) -> dict:
        filters = EVENT_FILTERS + """
            AND rowid <= :snapshot
            AND (:action IS NULL OR json_extract(payload,'$.action') = :action)
            AND (:query IS NULL
                 OR event_type IN (SELECT value FROM json_each(:label_types))
                 OR instr(casefold(event_type), :query) > 0
                 OR instr(casefold(json_extract(payload,'$.command_id')), :query) > 0
                 OR instr(casefold(json_extract(payload,'$.reason')), :query) > 0
                 OR instr(casefold(json_extract(payload,'$.actor')), :query) > 0
                 OR instr(casefold(json_extract(payload,'$.method')), :query) > 0)
        """
        with self._connect() as db:
            db.create_function("casefold", 1, lambda value: str(value or "").casefold(), deterministic=True)
            db.execute("BEGIN")
            if snapshot is None:
                snapshot = db.execute("SELECT COALESCE(MAX(rowid), 0) FROM access_events").fetchone()[0]
            params = {"snapshot": snapshot, "since": since, "until": until, "outcome": outcome,
                      "action": action, "query": query.casefold() if query else None,
                      "label_types": json.dumps(label_types)}
            total = db.execute(f"SELECT COUNT(*) FROM access_events {filters}", params).fetchone()[0]
            pages = max(1, (total + EVENT_PAGE_SIZE - 1) // EVENT_PAGE_SIZE)
            page = min(page, pages)
            rows = db.execute(f"""
                SELECT payload FROM access_events {filters}
                ORDER BY rowid DESC LIMIT :limit OFFSET :offset
            """, {**params, "limit": EVENT_PAGE_SIZE, "offset": (page - 1) * EVENT_PAGE_SIZE})
            return {"items": [json.loads(row[0]) for row in rows], "page": page,
                    "pages": pages, "page_size": EVENT_PAGE_SIZE, "total": total, "snapshot": snapshot}


    def command(self, command_id: str, fingerprint: str | None = None) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT fingerprint, result FROM door_commands WHERE command_id=?", (command_id,)).fetchone()
        if not row:
            return None
        if fingerprint is not None and fingerprint != row[0]:
            raise ValueError("command_id already used with different parameters")
        return json.loads(row[1])

    def last_pin_update(self):
        with self._connect() as db:
            row = db.execute("""
                SELECT result FROM door_commands
                WHERE json_extract(result, '$.action')='SET_PIN'
                ORDER BY rowid DESC LIMIT 1
            """).fetchone()
        return json.loads(row[0]) if row else None

    def claim_command(self, command_id: str, fingerprint: str, result: dict) -> bool:
        # Persist UNKNOWN before anything can be written to the actuator.
        with self._connect() as db:
            cursor = db.execute("INSERT OR IGNORE INTO door_commands VALUES (?, ?, ?)",
                                (command_id, fingerprint, json.dumps(result)))
            return cursor.rowcount == 1

    def finish_command(self, command_id: str, result: dict) -> None:
        with self._connect() as db:
            db.execute("UPDATE door_commands SET result=? WHERE command_id=?", (json.dumps(result), command_id))

    def record_board_event(self, event: dict) -> bool:
        """Event is validated by the Serial adapter. Commit event and outbox atomically."""
        event_id = event["event_id"]
        received = datetime.now(timezone.utc).isoformat()
        stamp = event["timestamp_ms"]
        timestamp = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat() if stamp is not None else None
        action = "LOCK" if event["action"] == "CLOSE" else "UNLOCK"
        payload = {"event_id": event_id, "event_type": "ACCESS_EVENT", "timestamp": timestamp,
                   "received_at": received, "mode": "serial", "action": action,
                   "method": event["method"], "actor": event["actor"],
                   "command_result": event["outcome"], "device_id": event["device_id"],
                   "board_event": event}
        serialized = json.dumps(payload, ensure_ascii=False)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT payload FROM access_events WHERE id=?", (event_id,)).fetchone()
            if previous:
                previous_event = json.loads(previous[0]).get("board_event")
                # Firmware and Gateway versions before lock history implied OPEN.
                if not isinstance(previous_event, dict) or {"action": "OPEN", **previous_event} != event:
                    raise ValueError("Conflicting content for board event ID")
                return False
            db.execute("INSERT INTO access_events VALUES (?, ?, ?, ?)",
                       (event_id, timestamp or received, "ACCESS_EVENT", serialized))
            db.execute("INSERT INTO outbox (id, event_id, payload, created_at) VALUES (?, ?, ?, ?)",
                       (str(uuid4()), event_id, serialized, received))
            device, journal, digits = event_id.split("-")
            sequence = digits.zfill(20)
            gap = db.execute("""
                SELECT first_seq, last_seq, missing FROM board_history_gaps
                WHERE device_id = ? AND journal_id = ? AND first_seq <= ?
                ORDER BY first_seq DESC LIMIT 1
            """, (device, journal, sequence)).fetchone()
            if gap and sequence <= gap[1]:
                start, _, missing = gap
                db.execute("""
                    UPDATE board_history_gaps SET missing = ?
                    WHERE device_id = ? AND journal_id = ? AND first_seq = ?
                """, (str(int(missing) - 1), device, journal, start))
        return True

    def record_board_gap(self, device, journal, first, last):
        """Merge reported loss ranges and count only events absent from SQLite."""
        prefix = f"{device}-{journal}-"
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            # Padded decimal strings retain uint64 ordering in SQLite.
            adjacent = db.execute("""
                SELECT first_seq, last_seq, missing FROM board_history_gaps
                WHERE device_id = ? AND journal_id = ? AND first_seq <= ? AND last_seq >= ?
                ORDER BY first_seq
            """, (device, journal, f"{last + 1:020d}", f"{first - 1:020d}")).fetchall()
            if len(adjacent) == 1 and int(adjacent[0][0]) <= first and last <= int(adjacent[0][1]):
                return

            missing = 0
            next_uncovered = first
            for stored_first, stored_last, stored_missing in adjacent:
                lower, upper = int(stored_first), int(stored_last)
                before_gap = min(last, lower - 1)
                if next_uncovered <= before_gap:
                    missing += _missing_in_range(db, prefix, next_uncovered, before_gap)
                next_uncovered = max(next_uncovered, upper + 1)
                missing += int(stored_missing)
            if next_uncovered <= last:
                missing += _missing_in_range(db, prefix, next_uncovered, last)

            if adjacent:
                first = min(first, int(adjacent[0][0]))
                last = max(last, int(adjacent[-1][1]))
                db.execute("""
                    DELETE FROM board_history_gaps
                    WHERE device_id = ? AND journal_id = ? AND first_seq BETWEEN ? AND ?
                """, (device, journal, f"{first:020d}", f"{last:020d}"))
            db.execute("INSERT INTO board_history_gaps VALUES (?, ?, ?, ?, ?)",
                       (device, journal, f"{first:020d}", f"{last:020d}", str(missing)))

    def history_missing(self, device):
        with self._connect() as db:
            rows = db.execute("SELECT missing FROM board_history_gaps WHERE device_id = ?", (device,))
            return sum(int(missing) for (missing,) in rows)


    def stats(self):
        with self._connect() as db:
            rows = db.execute("""
                SELECT json_extract(payload,'$.command_result'), COUNT(*)
                FROM access_events WHERE event_type = 'ACCESS_EVENT'
                  AND json_extract(payload,'$.action') = 'UNLOCK'
                GROUP BY 1
            """).fetchall()
        counts = dict(rows)
        return {"opened": counts.get("EXECUTED", 0),
                "failed": counts.get("FAILED", 0),
                "unconfirmed": counts.get("UNKNOWN", 0)}

    def users(self, model=None):
        with self._connect() as db:
            if model is not None:
                rows = db.execute("SELECT id,name,vectors FROM face_users WHERE active=1 AND model=?", (model,)).fetchall()
                return [(i, n, json.loads(v)) for i, n, v in rows]
            rows = db.execute("SELECT id,name,active,created_at,model FROM face_users ORDER BY name,id").fetchall()
        return [dict(id=i, name=n, active=bool(a), created_at=t, model=m) for i,n,a,t,m in rows]

    def enroll(self, name, model, vectors):
        user_id = str(uuid4())
        with self._connect() as db:
            db.execute("INSERT INTO face_users VALUES (?,?,?,?,?,?)",
                       (user_id, name, 1, datetime.now(timezone.utc).isoformat(), model, json.dumps(vectors)))
        return user_id

    def update_user(self, user_id, *, name=None, active=None):
        with self._connect() as db:
            return db.execute("UPDATE face_users SET name=COALESCE(?,name),active=COALESCE(?,active) WHERE id=?",
                              (name, active, user_id)).rowcount == 1

    def delete_user(self, user_id):
        with self._connect() as db:
            db.execute("PRAGMA secure_delete=ON")
            return db.execute("DELETE FROM face_users WHERE id=?", (user_id,)).rowcount == 1

    def outbox_batch(self):
        with self._connect() as db:
            return db.execute("SELECT id,payload FROM outbox WHERE synced_at IS NULL ORDER BY rowid LIMIT 20").fetchall()

    def outbox_timestamp(self, row_id, event_ms):
        # Time-series keys can collide in one millisecond. Assign a stable, unique
        # cloud timestamp and keep the actual event timestamp in the values.
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT cloud_ts FROM outbox WHERE id=?", (row_id,)).fetchone()[0]
            if existing is not None:
                return existing
            while db.execute("SELECT 1 FROM outbox WHERE cloud_ts=?", (event_ms,)).fetchone():
                event_ms += 1
            db.execute("UPDATE outbox SET cloud_ts=? WHERE id=?", (event_ms, row_id))
        return event_ms

    def outbox_result(self, row_id, acknowledged):
        with self._connect() as db:
            if acknowledged:
                db.execute("UPDATE outbox SET synced_at=? WHERE id=?", (datetime.now(timezone.utc).isoformat(), row_id))
            else:
                db.execute("UPDATE outbox SET retry_count=retry_count+1 WHERE id=?", (row_id,))
