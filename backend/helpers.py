"""
helpers.py: small shared tools used by the dashboard, events, members and bookings routes.

  * campus_now()            "today" in campus (Philippine) time, so dates never flip at UTC midnight
  * parse_event_start()     turns the text saved in events.start_time ("Dec 9, 2026 1:00 PM") into a datetime
  * fetch_events()          every event with its parsed date, club and check-in count
  * other_active_club()     the one-club rule: which OTHER club (approved or pending) is this user already in?
  * active_membership()     the user's current club (approved or pending), if any
  * log_activity()          writes one line to the activity feed shown on the dashboard
"""
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from database import get_db_connection

CAMPUS_TZ = timezone(timedelta(hours=8))      # Asia/Manila (no daylight saving)


def campus_now():
    """Current campus-local date and time (naive datetime)."""
    return datetime.now(CAMPUS_TZ).replace(tzinfo=None)


# ── Event dates ─────────────────────────────────────────────────────────────
_MONTHS = {m: i for i, m in enumerate(
    ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
_TEXT_DATE = re.compile(r'([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})')
_ISO_DATE = re.compile(r'(\d{4})-(\d{1,2})-(\d{1,2})')
_TIME = re.compile(r'(\d{1,2}):(\d{2})\s*([AaPp][Mm])?')


def parse_event_start(text):
    """'Dec 9, 2026 1:00 PM' / 'Jan 26, 2027 13:00' / '2026-12-09 09:00'  ->  datetime, or None."""
    if not text:
        return None
    text = str(text)
    m = _TEXT_DATE.search(text)
    if m and m.group(1)[:3].lower() in _MONTHS:
        month, day, year = _MONTHS[m.group(1)[:3].lower()], int(m.group(2)), int(m.group(3))
        rest = text[m.end():]
    else:
        m = _ISO_DATE.search(text)
        if not m:
            return None
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        rest = text[m.end():]
    hour = minute = 0
    t = _TIME.search(rest)
    if t:
        hour, minute, ampm = int(t.group(1)), int(t.group(2)), (t.group(3) or '').upper()
        if ampm == 'PM' and hour < 12:
            hour += 12
        elif ampm == 'AM' and hour == 12:
            hour = 0
    try:
        return datetime(year, month, day, hour, minute)
    except ValueError:
        return None


def format_date(dt):
    return f"{dt.strftime('%b')} {dt.day}, {dt.year}"          # "Dec 9, 2026"


def format_time(dt):
    return dt.strftime('%I:%M %p').lstrip('0')                  # "1:00 PM"


def fetch_events(conn):
    """All events, oldest first, each with a parsed 'dt' (datetime or None) and a check-in count."""
    rows = conn.execute('''
        SELECT e.id, e.title, e.description, e.speaker, e.start_time, e.venue, e.capacity, e.club_id,
               c.name AS club_name, c.acronym AS club_acronym,
               (SELECT COUNT(*) FROM attendance a WHERE a.event_id = e.id) AS attended
        FROM events e
        LEFT JOIN clubs c ON c.id = e.club_id
    ''').fetchall()
    events = []
    for r in rows:
        d = dict(r)
        d['dt'] = parse_event_start(d['start_time'])
        d['capacity'] = d['capacity'] or 200
        events.append(d)
    events.sort(key=lambda e: (e['dt'] is None, e['dt'] or datetime.max, e['id']))
    return events


def split_events(events, now=None):
    """(held, today, upcoming) by calendar day. Events with unreadable dates are left out of all three."""
    today = (now or campus_now()).date()
    held = [e for e in events if e['dt'] and e['dt'].date() < today]
    now_ = [e for e in events if e['dt'] and e['dt'].date() == today]
    ahead = [e for e in events if e['dt'] and e['dt'].date() > today]
    return held, now_, ahead


def summarize_events(events, now=None):
    """Numbers shown on the dashboard and the Events page. 'Held' = dated before today.
    Registration isn't stored anywhere, so attendance is measured against seat CAPACITY."""
    now = now or campus_now()
    held, today_events, ahead = split_events(events, now)
    horizon = now.date() + timedelta(days=30)
    within_30 = [e for e in today_events + ahead if e['dt'].date() <= horizon]
    capacity_held = sum(e['capacity'] for e in held)
    attended_held = sum(e['attended'] for e in held)
    return {
        "upcoming_30d": len(within_30),                       # today + the next 30 days
        "upcoming_total": len(today_events) + len(ahead),
        "held": len(held),
        "checkins": attended_held + sum(e['attended'] for e in today_events),
        "avg_attendance_pct": min(100, round(attended_held * 100 / capacity_held)) if capacity_held else None,
    }


# ── One club per person ─────────────────────────────────────────────────────
def other_active_club(conn, user_id, club_id):
    """Name of ANOTHER club this user is already in (approved or pending), else None."""
    row = conn.execute('''
        SELECT c.name FROM club_members cm JOIN clubs c ON c.id = cm.club_id
        WHERE cm.user_id = ? AND cm.club_id != ? AND cm.status IN ('Pending', 'Approved')
        LIMIT 1
    ''', (user_id, club_id)).fetchone()
    return row['name'] if row else None


def active_membership(conn, user_id):
    """The user's current club row (approved first, then pending), or None."""
    row = conn.execute('''
        SELECT cm.club_id, cm.role_in_club, cm.status, c.name, c.acronym
        FROM club_members cm JOIN clubs c ON c.id = cm.club_id
        WHERE cm.user_id = ? AND cm.status IN ('Approved', 'Pending')
        ORDER BY CASE cm.status WHEN 'Approved' THEN 0 ELSE 1 END
        LIMIT 1
    ''', (user_id,)).fetchone()
    return dict(row) if row else None


# ── Activity feed ───────────────────────────────────────────────────────────
def log_activity(kind, message, club_id=None, actor_id=None):
    """Append one line to the dashboard's activity feed.
    Opens its own connection, so call it AFTER the caller's commit. Never raises: a logging
    problem must not break the real action."""
    try:
        conn = get_db_connection()
        try:
            with conn:
                conn.execute('INSERT INTO activity_log (kind, message, club_id, actor_id) VALUES (?, ?, ?, ?)',
                             (kind, message, club_id, actor_id))
        finally:
            conn.close()
    except Exception as e:                                     # pragma: no cover
        print('Activity log warning:', e)
