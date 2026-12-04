"""Local SQLite CRM and deterministic tool-using hospitality agent."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

SEGMENTS = ("New", "Returning", "VIP", "Corporate")
PRIORITIES = ("Low", "Normal", "High")
BOOKING_STATUSES = ("Confirmed", "Completed", "Cancelled")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_SEARCH_PATTERN = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _clean_text(value: Any, label: str, *, maximum: int = 200) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{label} must be text.")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{label} is required.")
    if len(cleaned) > maximum:
        raise ValueError(f"{label} must be at most {maximum} characters.")
    return cleaned


def _iso_date(value: str, label: str) -> str:
    cleaned = _clean_text(value, label, maximum=80)
    try:
        return date.fromisoformat(cleaned).isoformat()
    except ValueError as error:
        raise ValueError(f"{label} must use YYYY-MM-DD format.") from error


class HospitalityCRM:
    """Transactional SQLite CRM for synthetic hospitality demo data."""

    def __init__(self, database_path: str | Path = "hospitality_crm.sqlite3") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS guests (
                    guest_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    phone TEXT NOT NULL DEFAULT '',
                    segment TEXT NOT NULL CHECK (segment IN ('New','Returning','VIP','Corporate')),
                    preferences_json TEXT NOT NULL DEFAULT '[]',
                    loyalty_points INTEGER NOT NULL DEFAULT 0 CHECK (loyalty_points >= 0),
                    visit_count INTEGER NOT NULL DEFAULT 0 CHECK (visit_count >= 0),
                    lifetime_spend REAL NOT NULL DEFAULT 0 CHECK (lifetime_spend >= 0),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bookings (
                    booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guest_id INTEGER NOT NULL REFERENCES guests(guest_id),
                    service_date TEXT NOT NULL,
                    service_type TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('Confirmed','Completed','Cancelled')),
                    amount REAL NOT NULL CHECK (amount >= 0),
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS interactions (
                    interaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guest_id INTEGER NOT NULL REFERENCES guests(guest_id),
                    channel TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    outcome TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS follow_ups (
                    follow_up_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guest_id INTEGER NOT NULL REFERENCES guests(guest_id),
                    title TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    priority TEXT NOT NULL CHECK (priority IN ('Low','Normal','High')),
                    status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','Done','Cancelled')),
                    created_at TEXT NOT NULL
                );
                """
            )

    def seed_demo_data(self) -> None:
        guests = (
            ("Aarav Mehta", "aarav.mehta@example.com", "+91-90000-10001", "VIP", ["spa", "wellness", "quiet room"], 1840, 8, 2450.0),
            ("Maya Iyer", "maya.iyer@example.com", "+91-90000-10002", "Returning", ["vegetarian", "local cuisine"], 760, 4, 980.0),
            ("Rohan Kapoor", "rohan.kapoor@example.com", "+91-90000-10003", "Corporate", ["business", "late checkout"], 520, 3, 1375.0),
            ("Nisha Rao", "nisha.rao@example.com", "+91-90000-10004", "Returning", ["family", "pool"], 410, 2, 640.0),
            ("Elena D'Souza", "elena.dsouza@example.com", "+91-90000-10005", "New", ["vegan", "sustainability"], 90, 1, 180.0),
        )
        today = date.today()
        with self._connection() as connection:
            if connection.execute("SELECT COUNT(*) FROM guests").fetchone()[0] != 0:
                return
            now = _utc_now()
            connection.executemany(
                """
                INSERT INTO guests
                    (name,email,phone,segment,preferences_json,loyalty_points,visit_count,lifetime_spend,created_at)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                [
                    (name, email, phone, segment, json.dumps(preferences), points, visits, spend, now)
                    for name, email, phone, segment, preferences, points, visits, spend in guests
                ],
            )
            guest_ids = {
                row["email"]: row["guest_id"]
                for row in connection.execute("SELECT guest_id,email FROM guests")
            }
            bookings = (
                ("aarav.mehta@example.com", -18, "Wellness retreat", "Completed", 420.0, "Spa and wellness stay"),
                ("aarav.mehta@example.com", 12, "Suite stay", "Confirmed", 680.0, "Quiet room requested"),
                ("maya.iyer@example.com", -35, "Dining experience", "Completed", 145.0, "Vegetarian tasting menu"),
                ("rohan.kapoor@example.com", 5, "Business stay", "Confirmed", 390.0, "Late checkout requested"),
                ("nisha.rao@example.com", 21, "Family weekend", "Confirmed", 510.0, "Pool access"),
            )
            connection.executemany(
                """
                INSERT INTO bookings (guest_id,service_date,service_type,status,amount,notes,created_at)
                VALUES (?,?,?,?,?,?,?)
                """,
                [
                    (guest_ids[email], (today + timedelta(days=offset)).isoformat(), service, status, amount, notes, now)
                    for email, offset, service, status, amount, notes in bookings
                ],
            )
            connection.execute(
                """
                INSERT INTO interactions (guest_id,channel,summary,outcome,created_at)
                VALUES (?, 'Email', 'Welcome and preference confirmation', 'Preferences recorded', ?)
                """,
                (guest_ids["elena.dsouza@example.com"], now),
            )

    @staticmethod
    def _guest_dict(row: sqlite3.Row) -> dict[str, Any]:
        guest = dict(row)
        guest["preferences"] = json.loads(guest.pop("preferences_json"))
        return guest

    def add_guest(
        self,
        name: str,
        email: str,
        phone: str = "",
        segment: str = "New",
        preferences: list[str] | None = None,
    ) -> dict[str, Any]:
        name = _clean_text(name, "Guest name", maximum=120)
        email = _clean_text(email, "Email", maximum=254).lower()
        if not EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Enter a valid email address.")
        if segment not in SEGMENTS:
            raise ValueError(f"Segment must be one of: {', '.join(SEGMENTS)}.")
        if not isinstance(phone, str) or len(phone.strip()) > 40:
            raise ValueError("Phone must be text of at most 40 characters.")
        if preferences is None:
            preferences = []
        if not isinstance(preferences, list) or any(not isinstance(item, str) for item in preferences):
            raise ValueError("Preferences must be a list of text tags.")
        tags = sorted({tag.strip().casefold() for tag in preferences if tag.strip()})
        if any(len(tag) > 40 for tag in tags):
            raise ValueError("Each preference tag must be at most 40 characters.")
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO guests
                    (name,email,phone,segment,preferences_json,created_at)
                VALUES (?,?,?,?,?,?)
                """,
                (name, email, phone.strip(), segment, json.dumps(tags), _utc_now()),
            )
            row = connection.execute("SELECT * FROM guests WHERE guest_id = ?", (cursor.lastrowid,)).fetchone()
            return self._guest_dict(row)

    def update_guest(self, email: str, segment: str, preferences: list[str]) -> dict[str, Any]:
        email = _clean_text(email, "Email", maximum=254).lower()
        if segment not in SEGMENTS:
            raise ValueError(f"Segment must be one of: {', '.join(SEGMENTS)}.")
        if not isinstance(preferences, list) or any(not isinstance(item, str) for item in preferences):
            raise ValueError("Preferences must be a list of text tags.")
        tags = sorted({tag.strip().casefold() for tag in preferences if tag.strip()})
        if any(len(tag) > 40 for tag in tags):
            raise ValueError("Each preference tag must be at most 40 characters.")
        with self._connection() as connection:
            cursor = connection.execute(
                "UPDATE guests SET segment = ?, preferences_json = ? WHERE email = ? COLLATE NOCASE",
                (segment, json.dumps(tags), email),
            )
            if cursor.rowcount == 0:
                raise ValueError("No guest found for that email address.")
            row = connection.execute("SELECT * FROM guests WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
            return self._guest_dict(row)

    def get_guest(self, reference: str) -> dict[str, Any] | None:
        reference = _clean_text(reference, "Guest reference", maximum=254)
        with self._connection() as connection:
            if "@" in reference:
                row = connection.execute("SELECT * FROM guests WHERE email = ? COLLATE NOCASE", (reference,)).fetchone()
            else:
                row = connection.execute("SELECT * FROM guests WHERE name = ? COLLATE NOCASE", (reference,)).fetchone()
            return self._guest_dict(row) if row else None

    def list_guests(self, search: str = "", segment: str = "All") -> list[dict[str, Any]]:
        query = """
            SELECT guest_id,name,email,phone,segment,preferences_json,loyalty_points,visit_count,lifetime_spend,created_at
            FROM guests
        """
        clauses, params = [], []
        if search.strip():
            clauses.append("(name LIKE ? COLLATE NOCASE OR email LIKE ? COLLATE NOCASE)")
            params.extend((f"%{search.strip()}%", f"%{search.strip()}%"))
        if segment != "All":
            if segment not in SEGMENTS:
                raise ValueError("Unknown guest segment.")
            clauses.append("segment = ?")
            params.append(segment)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY name COLLATE NOCASE"
        with self._connection() as connection:
            return [self._guest_dict(row) for row in connection.execute(query, params)]

    def list_bookings(self, email: str = "", limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("Booking limit must be from 1 to 500.")
        query = """
            SELECT b.booking_id,g.name,g.email,b.service_date,b.service_type,b.status,b.amount,b.notes
            FROM bookings b JOIN guests g ON g.guest_id = b.guest_id
        """
        params: list[Any] = []
        if email.strip():
            query += " WHERE g.email = ? COLLATE NOCASE"
            params.append(email.strip())
        query += " ORDER BY b.service_date DESC,b.booking_id DESC LIMIT ?"
        params.append(limit)
        with self._connection() as connection:
            return [dict(row) for row in connection.execute(query, params)]

    def create_booking(
        self,
        email: str,
        service_date: str,
        service_type: str,
        amount: float,
        notes: str = "",
    ) -> dict[str, Any]:
        email = _clean_text(email, "Email", maximum=254).lower()
        service_date = _iso_date(service_date, "Service date")
        service_type = _clean_text(service_type, "Service type", maximum=100)
        if isinstance(amount, bool):
            raise TypeError("Amount must be a non-negative number.")
        try:
            amount = float(amount)
        except (TypeError, ValueError) as error:
            raise ValueError("Amount must be a non-negative number.") from error
        if not math.isfinite(amount) or amount < 0:
            raise ValueError("Amount must be a finite non-negative number.")
        if not isinstance(notes, str) or len(notes.strip()) > 500:
            raise ValueError("Notes must be text of at most 500 characters.")
        with self._connection() as connection:
            guest = connection.execute("SELECT guest_id FROM guests WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
            if not guest:
                raise ValueError("No guest found for that email address.")
            cursor = connection.execute(
                """
                INSERT INTO bookings (guest_id,service_date,service_type,status,amount,notes,created_at)
                VALUES (?,?,?,'Confirmed',?,?,?)
                """,
                (guest["guest_id"], service_date, service_type, amount, notes.strip(), _utc_now()),
            )
            row = connection.execute(
                """
                SELECT b.booking_id,g.name,g.email,b.service_date,b.service_type,b.status,b.amount,b.notes
                FROM bookings b JOIN guests g ON g.guest_id=b.guest_id WHERE b.booking_id=?
                """,
                (cursor.lastrowid,),
            ).fetchone()
            return dict(row)

    def complete_booking(self, booking_id: int) -> dict[str, Any]:
        if isinstance(booking_id, bool):
            raise TypeError("Booking ID must be a positive integer.")
        try:
            numeric_id = float(booking_id)
        except (TypeError, ValueError) as error:
            raise ValueError("Booking ID must be a positive integer.") from error
        if not math.isfinite(numeric_id) or not numeric_id.is_integer() or numeric_id < 1:
            raise ValueError("Booking ID must be a positive integer.")
        booking_id = int(numeric_id)
        with self._connection() as connection:
            row = connection.execute(
                "SELECT b.*,g.email FROM bookings b JOIN guests g ON g.guest_id=b.guest_id WHERE b.booking_id=?",
                (booking_id,),
            ).fetchone()
            if not row:
                raise ValueError("Booking was not found.")
            if row["status"] != "Confirmed":
                raise ValueError("Only confirmed bookings can be completed.")
            connection.execute("UPDATE bookings SET status='Completed' WHERE booking_id=?", (booking_id,))
            earned_points = int(row["amount"] // 10)
            connection.execute(
                """
                UPDATE guests SET visit_count=visit_count+1,lifetime_spend=lifetime_spend+?,
                    loyalty_points=loyalty_points+? WHERE guest_id=?
                """,
                (row["amount"], earned_points, row["guest_id"]),
            )
            connection.execute(
                """
                INSERT INTO interactions (guest_id,channel,summary,outcome,created_at)
                VALUES (?, 'CRM', ?, ?, ?)
                """,
                (row["guest_id"], f"Booking {booking_id} completed", f"{earned_points} loyalty points earned", _utc_now()),
            )
            return {"booking_id": booking_id, "status": "Completed", "loyalty_points_earned": earned_points}

    def create_follow_up(
        self,
        email: str,
        title: str,
        due_date: str,
        priority: str = "Normal",
    ) -> dict[str, Any]:
        email = _clean_text(email, "Email", maximum=254).lower()
        title = _clean_text(title, "Follow-up title", maximum=160)
        due_date = _iso_date(due_date, "Due date")
        if priority not in PRIORITIES:
            raise ValueError(f"Priority must be one of: {', '.join(PRIORITIES)}.")
        with self._connection() as connection:
            guest = connection.execute("SELECT guest_id,name FROM guests WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
            if not guest:
                raise ValueError("No guest found for that email address.")
            cursor = connection.execute(
                """
                INSERT INTO follow_ups (guest_id,title,due_date,priority,created_at)
                VALUES (?,?,?,?,?)
                """,
                (guest["guest_id"], title, due_date, priority, _utc_now()),
            )
            return {
                "follow_up_id": cursor.lastrowid,
                "guest_name": guest["name"],
                "email": email,
                "title": title,
                "due_date": due_date,
                "priority": priority,
                "status": "Open",
            }

    def list_follow_ups(self, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("Follow-up limit must be from 1 to 500.")
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT f.follow_up_id,g.name,g.email,f.title,f.due_date,f.priority,f.status
                FROM follow_ups f JOIN guests g ON g.guest_id=f.guest_id
                ORDER BY CASE f.status WHEN 'Open' THEN 0 ELSE 1 END,f.due_date,f.follow_up_id
                LIMIT ?
                """,
                (limit,),
            )
            return [dict(row) for row in rows]

    def record_interaction(self, email: str, channel: str, summary: str, outcome: str = "") -> None:
        email = _clean_text(email, "Email", maximum=254).lower()
        channel = _clean_text(channel, "Channel", maximum=40)
        summary = _clean_text(summary, "Interaction summary", maximum=500)
        if not isinstance(outcome, str) or len(outcome.strip()) > 300:
            raise ValueError("Outcome must be text of at most 300 characters.")
        with self._connection() as connection:
            guest = connection.execute("SELECT guest_id FROM guests WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
            if not guest:
                raise ValueError("No guest found for that email address.")
            connection.execute(
                """
                INSERT INTO interactions (guest_id,channel,summary,outcome,created_at)
                VALUES (?,?,?,?,?)
                """,
                (guest["guest_id"], channel, summary, outcome.strip(), _utc_now()),
            )

    def list_interactions(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT i.interaction_id,g.name,g.email,i.channel,i.summary,i.outcome,i.created_at
                FROM interactions i JOIN guests g ON g.guest_id=i.guest_id
                ORDER BY i.interaction_id DESC LIMIT ?
                """,
                (limit,),
            )
            return [dict(row) for row in rows]

    def campaign_audience(self, segment: str, campaign_name: str, offer: str) -> list[dict[str, str]]:
        campaign_name = _clean_text(campaign_name, "Campaign name", maximum=120)
        offer = _clean_text(offer, "Offer", maximum=200)
        guests = self.list_guests(segment=segment)
        audience = []
        for guest in guests:
            first_name = guest["name"].split()[0]
            audience.append({
                "name": guest["name"],
                "email": guest["email"],
                "segment": guest["segment"],
                "personalized_message": f"Hi {first_name}, enjoy {offer} on your next Best Hospitality visit.",
                "campaign": campaign_name,
            })
        return audience

    def dashboard(self) -> dict[str, Any]:
        with self._connection() as connection:
            guest_count = connection.execute("SELECT COUNT(*) FROM guests").fetchone()[0]
            booking_count = connection.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
            upcoming_count = connection.execute(
                "SELECT COUNT(*) FROM bookings WHERE status='Confirmed' AND service_date>=?",
                (date.today().isoformat(),),
            ).fetchone()[0]
            completed_revenue = connection.execute(
                "SELECT COALESCE(SUM(amount),0) FROM bookings WHERE status='Completed'"
            ).fetchone()[0]
            open_follow_ups = connection.execute("SELECT COUNT(*) FROM follow_ups WHERE status='Open'").fetchone()[0]
            segment_rows = connection.execute(
                "SELECT segment,COUNT(*) AS guests FROM guests GROUP BY segment ORDER BY segment"
            ).fetchall()
            return {
                "guest_count": guest_count,
                "booking_count": booking_count,
                "upcoming_bookings": upcoming_count,
                "completed_revenue": round(float(completed_revenue), 2),
                "open_follow_ups": open_follow_ups,
                "segments": [dict(row) for row in segment_rows],
            }

    def personalized_offer(self, guest: dict[str, Any]) -> dict[str, str]:
        preferences = set(guest["preferences"])
        if preferences & {"spa", "wellness"}:
            offer, reason = "a wellness credit with a quiet-room preference", "matches recorded wellness and room preferences"
        elif preferences & {"vegan", "vegetarian"}:
            offer, reason = "a plant-forward tasting experience", "matches recorded dining preferences"
        elif preferences & {"family", "pool"}:
            offer, reason = "a family poolside package", "matches recorded family and recreation preferences"
        elif guest["segment"] == "Corporate" or "business" in preferences:
            offer, reason = "a business-stay package with late checkout", "matches the corporate travel profile"
        elif guest["segment"] == "VIP":
            offer, reason = "a priority-arrival and loyalty upgrade", "recognizes VIP loyalty status"
        else:
            offer, reason = "a returning-guest loyalty bonus", "encourages a personalized return visit"
        return {"offer": offer, "reason": reason}


class HospitalityAgent:
    """Small deterministic planner that selects and executes CRM tools."""

    def __init__(self, crm: HospitalityCRM) -> None:
        self.crm = crm
        self.tools = {
            "lookup_guest": self._lookup_guest,
            "list_bookings": self._list_bookings,
            "recommend_offer": self._recommend_offer,
            "create_follow_up": self._create_follow_up,
            "crm_snapshot": self.crm.dashboard,
        }

    def _resolve_reference(self, message: str) -> str | None:
        email_match = EMAIL_SEARCH_PATTERN.search(message)
        if email_match:
            return email_match.group(0)
        candidates = [
            guest["name"]
            for guest in self.crm.list_guests()
            if guest["name"].casefold() in message.casefold()
        ]
        return candidates[0] if len(candidates) == 1 else None

    def _lookup_guest(self, reference: str) -> dict[str, Any]:
        guest = self.crm.get_guest(reference)
        if not guest:
            raise ValueError(f"No CRM guest matched '{reference}'.")
        return guest

    def _list_bookings(self, guest: dict[str, Any]) -> list[dict[str, Any]]:
        return self.crm.list_bookings(email=guest["email"])

    def _recommend_offer(self, guest: dict[str, Any]) -> dict[str, str]:
        return self.crm.personalized_offer(guest)

    def _create_follow_up(self, guest: dict[str, Any], title: str) -> dict[str, Any]:
        due_date = (date.today() + timedelta(days=1)).isoformat()
        return self.crm.create_follow_up(guest["email"], title, due_date, "Normal")

    def run(self, message: str) -> dict[str, Any]:
        message = _clean_text(message, "Agent request", maximum=1000)
        lower = message.casefold()
        reference = self._resolve_reference(message)
        is_follow_up = any(token in lower for token in ("follow up", "follow-up", "callback"))
        explicit_follow_up = is_follow_up and any(token in lower for token in ("create", "schedule", "add", "remind"))
        is_booking = bool(re.search(r"\b(?:bookings?|reservations?|stays?)\b", lower))
        is_offer = any(token in lower for token in ("offer", "recommend", "loyalty", "preference"))

        if (explicit_follow_up or is_booking or is_offer) and reference is None:
            return {
                "answer": "Please include a guest's exact name or email so I can work with the correct CRM record.",
                "plan": [],
                "tool_calls": [],
            }

        if explicit_follow_up:
            plan = ["lookup_guest", "create_follow_up"]
        elif is_booking:
            plan = ["lookup_guest", "list_bookings"]
        elif is_offer:
            plan = ["lookup_guest", "recommend_offer"]
        else:
            plan = ["crm_snapshot"]

        tool_calls = []
        results: dict[str, Any] = {}
        for tool_name in plan:
            if tool_name == "lookup_guest":
                result = self.tools[tool_name](reference)
            elif tool_name == "list_bookings" or tool_name == "recommend_offer":
                result = self.tools[tool_name](results["lookup_guest"])
            elif tool_name == "create_follow_up":
                title = f"Personalized follow-up: {message[:110]}"
                result = self.tools[tool_name](results["lookup_guest"], title)
            else:
                result = self.tools[tool_name]()
            results[tool_name] = result
            tool_calls.append({"tool": tool_name, "result": result})

        if explicit_follow_up:
            task = results["create_follow_up"]
            answer = f"Created follow-up #{task['follow_up_id']} for {task['guest_name']} on {task['due_date']}."
            self.crm.record_interaction(task["email"], "CRM Agent", "Follow-up task created", answer)
        elif is_booking:
            guest = results["lookup_guest"]
            bookings = results["list_bookings"]
            answer = f"Found {len(bookings)} booking(s) for {guest['name']}. Their current reservations are included in the tool results."
            self.crm.record_interaction(guest["email"], "CRM Agent", "Reservation history reviewed", answer)
        elif is_offer:
            guest = results["lookup_guest"]
            offer = results["recommend_offer"]
            answer = f"Recommended for {guest['name']}: {offer['offer']} ({offer['reason']}). This is a draft recommendation only."
            self.crm.record_interaction(guest["email"], "CRM Agent", "Personalized offer recommendation generated", answer)
        else:
            snapshot = results["crm_snapshot"]
            answer = (
                f"CRM snapshot: {snapshot['guest_count']} guests, {snapshot['upcoming_bookings']} upcoming bookings, "
                f"{snapshot['open_follow_ups']} open follow-ups, and {snapshot['completed_revenue']:,.2f} in completed booking revenue."
            )
        return {"answer": answer, "plan": plan, "tool_calls": tool_calls}


def default_crm() -> HospitalityCRM:
    crm = HospitalityCRM(Path(__file__).with_name("hospitality_crm.sqlite3"))
    crm.seed_demo_data()
    return crm
