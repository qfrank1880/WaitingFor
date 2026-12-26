"""SQLite 持久化。列表只读缩略图，打开预览时才取大图。"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
import sqlite3


@dataclass(frozen=True)
class Card:
    id: int
    who: str
    what: str
    source_text: str
    created_at: float
    closed_on: str | None
    thumbnail: bytes
    candidate: str = ""
    source_app: str = ""
    source_title: str = ""
    source_aumid: str = ""

    def days(self, today=None):
        end = date.fromisoformat(self.closed_on) if self.closed_on else today or date.today()
        return max(0, (end - datetime.fromtimestamp(self.created_at).date()).days)

    def color(self):
        days = self.days()
        return "red" if days >= 7 else "yellow" if days >= 3 else "normal"


_COLUMNS = "id, who, what, source_text, created_at, closed_on, thumbnail, candidate, source_app, source_title, source_aumid"
_SCHEMA = """
    CREATE TABLE IF NOT EXISTS cards (
        id INTEGER PRIMARY KEY,
        who TEXT NOT NULL DEFAULT '',
        what TEXT NOT NULL DEFAULT '',
        source_text TEXT NOT NULL DEFAULT '',
        created_at REAL NOT NULL,
        closed_on TEXT,
        thumbnail BLOB NOT NULL DEFAULT X'',
        picture BLOB NOT NULL DEFAULT X'',
        candidate TEXT NOT NULL DEFAULT '',
        source_app TEXT NOT NULL DEFAULT '',
        source_title TEXT NOT NULL DEFAULT '',
        source_aumid TEXT NOT NULL DEFAULT ''
    )
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path.resolve()
        self.events = path.parent / "events.log"
        self.db = sqlite3.connect(path)
        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                fields = {r[1] for r in self.db.execute("PRAGMA table_info(cards)")}
                version = self.db.execute("PRAGMA user_version").fetchone()[0]
                if "created_on" in fields:
                    self.db.execute("ALTER TABLE cards RENAME TO old_cards")
                    self.db.execute(_SCHEMA)
                    # The previous format kept calendar dates and small images only.
                    # Keep original text, archived results and the best image available.
                    self.db.execute("""
                        INSERT INTO cards(id, who, what, source_text, created_at, closed_on, thumbnail)
                        SELECT id, who, what,
                               CASE WHEN result = '' THEN source_text WHEN source_text = '' THEN result
                                    ELSE source_text || char(10) || result END,
                               unixepoch(created_on, 'utc'), closed_on, thumbnail
                        FROM old_cards
                    """)
                    self.db.execute("DROP TABLE old_cards")
                    self.db.execute("DROP TABLE IF EXISTS settings")
                elif fields and version == 0:
                    # Project the unversioned window-board format onto the current schema.
                    columns = "id, who, what, source_text, created_at, closed_on, thumbnail, picture"
                    self.db.execute("ALTER TABLE cards RENAME TO old_cards")
                    self.db.execute(_SCHEMA)
                    self.db.execute(f"INSERT INTO cards({columns}) SELECT {columns} FROM old_cards")
                    self.db.execute("DROP TABLE old_cards")
                else:
                    self.db.execute(_SCHEMA)
                fields = {r[1] for r in self.db.execute("PRAGMA table_info(cards)")}
                if "candidate" not in fields:
                    self.db.execute("ALTER TABLE cards ADD COLUMN candidate TEXT NOT NULL DEFAULT ''")
                for name in ("source_app", "source_title", "source_aumid"):
                    if name not in fields:
                        self.db.execute(f"ALTER TABLE cards ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
                self.db.execute("CREATE TABLE IF NOT EXISTS local_state (key TEXT PRIMARY KEY)")
                self.db.execute("DROP TABLE IF EXISTS shortcuts")
                self.db.execute("PRAGMA user_version=3")
            self.archive_old()
            try:
                self.events.touch(exist_ok=True)
            except OSError:
                pass
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def notice_once(self, key):
        with self.db:
            result = self.db.execute("INSERT OR IGNORE INTO local_state VALUES(?)", (key,))
        return result.rowcount > 0

    def _event(self, action):
        try:
            with self.events.open("a", encoding="utf-8") as file:
                file.write(datetime.now().isoformat(timespec="seconds") + "," + action + "\n")
        except OSError:
            pass  # Keep the captured record when the event file cannot be appended.

    def active(self):
        rows = self.db.execute(f"SELECT {_COLUMNS} FROM cards WHERE closed_on IS NULL ORDER BY created_at, id")
        return [Card(*row) for row in rows]

    def archived(self):
        rows = self.db.execute(f"SELECT {_COLUMNS} FROM cards WHERE closed_on IS NOT NULL ORDER BY closed_on DESC, id DESC")
        return [Card(*row) for row in rows]

    def add(self, who="", what="", source_text="", thumbnail=b"", picture=b"", created_at=None,
            *, source_app="", source_title="", source_aumid=""):
        with self.db:
            row = self.db.execute(
                """INSERT INTO cards(who, what, source_text, thumbnail, picture, created_at,
                                     source_app, source_title, source_aumid) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (who, what, source_text, thumbnail, picture,
                 datetime.now().timestamp() if created_at is None else created_at,
                 source_app[:256], source_title[:512], source_aumid[:256]),
            )
        self._event("add")
        return row.lastrowid

    def backfill_source(self, card_id, *, source_app="", source_title="", source_aumid=""):
        if not source_app and not source_aumid:
            return False
        with self.db:
            result = self.db.execute("""UPDATE cards SET source_app=?, source_title=?, source_aumid=?
                WHERE id=? AND closed_on IS NULL AND source_app='' AND source_aumid=''""",
                (source_app[:256], source_title[:512], source_aumid[:256], card_id))
        return result.rowcount > 0

    def name(self, card_id, who, what):
        with self.db:
            self.db.execute("""
                UPDATE cards SET what = CASE WHEN who = '' AND ? = '' THEN what ELSE ? END, who = ?, candidate=''
                WHERE id = ? AND closed_on IS NULL
            """, (what, what, who, card_id))

    def suggest(self, card_id, candidate):
        with self.db:
            self.db.execute("""UPDATE cards SET candidate=? WHERE id=? AND who='' AND candidate=''
                AND closed_on IS NULL""", (candidate, card_id))

    def save_picture(self, card_id, picture, thumb):
        with self.db:
            self.db.execute("UPDATE cards SET picture=?, thumbnail=? WHERE id=?", (picture, thumb, card_id))

    def picture(self, card_id):
        row = self.db.execute(
            "SELECT CASE WHEN length(picture)>0 THEN picture ELSE thumbnail END FROM cards WHERE id=?",
            (card_id,),
        ).fetchone()
        return row[0] if row else b""

    def finish(self, card_id):
        with self.db:
            result = self.db.execute("UPDATE cards SET closed_on=? WHERE id=? AND closed_on IS NULL",
                                     (date.today().isoformat(), card_id))
        if result.rowcount:
            self._event("done")

    def restart(self, card_id):
        with self.db:
            result = self.db.execute("UPDATE cards SET closed_on=NULL, created_at=? "
                                     "WHERE id=? AND closed_on IS NOT NULL",
                                     (datetime.now().timestamp(),card_id))
        if result.rowcount:
            self._event("restart")

    def clear_all(self):
        self.db.execute("PRAGMA secure_delete=ON")
        with self.db:
            self.db.execute("DELETE FROM cards")
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.db.execute("VACUUM")
        live = {self.path.name + suffix for suffix in ("", "-wal", "-shm", "-journal")}
        images = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
        for path in self.path.parent.iterdir():
            name = path.name.lower()
            database = path.suffix.lower() in {".sqlite3", ".sqlite", ".db"} or name.endswith(
                (".sqlite3-wal", ".sqlite3-shm", ".sqlite3-journal", ".db-wal", ".db-shm", ".db-journal"))
            if path.name not in live and (database or path.suffix.lower() in images) and path.is_file():
                path.unlink()

    def archive_old(self, today=None):
        today = today or date.today()
        cutoff = datetime.combine(today - timedelta(days=14), time.min).timestamp()
        with self.db:
            self.db.execute("UPDATE cards SET closed_on=? WHERE closed_on IS NULL AND created_at < ?",
                            (today.isoformat(), cutoff))
