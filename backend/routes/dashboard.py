"""
dashboard.py: the numbers behind the dashboard, computed live from the database.

  GET /api/dashboard   role-aware payload
        admin / faculty  -> layout "admin":  campus-wide totals, subsystem cards, recent activity
        everyone else    -> layout "member": upcoming count, today's / next event, my club, event list
  GET /api/activity    longer activity feed ("View all"), admin and faculty only
"""
from flask import Blueprint, jsonify, request

from database import get_db_connection
from permissions import current_user
import helpers

dashboard_bp = Blueprint('dashboard', __name__)

ADMIN_LAYOUT_ROLES = {'admin', 'faculty'}


def _iso(ts):
    # SQLite stores UTC; the trailing Z lets the browser show the viewer's local time
    return ts.replace(' ', 'T') + 'Z' if ts else None


def _activity(conn, limit):
    rows = conn.execute('''
        SELECT a.id, a.kind, a.message, a.created_at,
               c.acronym AS club_acronym, c.name AS club_name, u.name AS actor_name
        FROM activity_log a
        LEFT JOIN clubs c ON c.id = a.club_id
        LEFT JOIN users u ON u.id = a.actor_id
        ORDER BY a.created_at DESC, a.id DESC
        LIMIT ?
    ''', (limit,)).fetchall()
    return [{
        "id": r['id'],
        "kind": r['kind'],
        "message": r['message'],
        "source": r['club_acronym'] or r['club_name'] or r['actor_name'] or 'Campus',
        "created_at": _iso(r['created_at']),
    } for r in rows]


def _event_card(e, today):
    dt = e['dt']
    return {
        "id": e['id'],
        "name": e['title'],
        "club": e['club_name'] or 'Unassigned',
        "club_acronym": e['club_acronym'] or '',
        "date": helpers.format_date(dt),
        "time": helpers.format_time(dt),
        "venue": e['venue'] or '',
        "is_today": dt.date() == today,
    }


def _admin_payload(conn, user):
    now = helpers.campus_now()
    ev = helpers.summarize_events(helpers.fetch_events(conn), now)

    one = lambda sql: conn.execute(sql).fetchone()[0] or 0
    active_clubs = one("SELECT COUNT(*) FROM clubs WHERE COALESCE(status, 'Active') = 'Active'")
    members = one("SELECT COUNT(DISTINCT user_id) FROM club_members WHERE status = 'Approved'")
    led_clubs = one('''
        SELECT COUNT(DISTINCT c.id) FROM clubs c JOIN club_members cm ON cm.club_id = c.id
        WHERE COALESCE(c.status, 'Active') = 'Active' AND cm.status = 'Approved' AND cm.role_in_club = 'President'
    ''')
    b = conn.execute('''
        SELECT COALESCE(SUM(status = 'Pending'), 0)                    AS pending,
               COALESCE(SUM(status = 'Approved'), 0)                   AS approved,
               COALESCE(SUM(status IN ('Rejected', 'Denied')), 0)      AS declined,
               COUNT(*)                                                AS total
        FROM bookings
    ''').fetchone()
    venues = one("SELECT COUNT(*) FROM venues")
    pct = lambda part, whole: round(part * 100 / whole) if whole else 0

    return {
        "layout": "admin",
        "can_approve": user['role'] == 'admin',      # bookings.py only lets admins decide
        "user": {"name": user['name'], "role": user['role']},
        "stats": {
            "active_clubs": active_clubs,
            "pending_bookings": b['pending'],
            "upcoming_events": ev['upcoming_30d'],
            "total_members": members,
        },
        "subsystems": {
            "directory": {"clubs": active_clubs, "members": members,
                          "progress": pct(led_clubs, active_clubs)},          # clubs that have a President
            "booking": {"pending": b['pending'], "venues": venues,
                        "progress": pct(b['approved'] + b['declined'], b['total'])},   # requests already decided
            "events": {"upcoming": ev['upcoming_total'], "checkins": ev['checkins'],
                       "progress": ev['avg_attendance_pct'] or 0},            # avg attendance vs seat capacity
        },
        "activity": _activity(conn, 8),
    }


def _member_payload(conn, user):
    now = helpers.campus_now()
    today = now.date()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS event_registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(event_id, user_id)
        )
    ''')
    joined_ids = {r[0] for r in conn.execute('SELECT event_id FROM event_registrations WHERE user_id = ?', (user['id'],)).fetchall()}
    events = [e for e in helpers.fetch_events(conn) if e['id'] in joined_ids]
    _, today_events, ahead = helpers.split_events(events, now)
    summary = helpers.summarize_events(events, now)

    if today_events:
        state, current = 'today', _event_card(today_events[0], today)
    elif ahead:
        state, current = 'next', _event_card(ahead[0], today)
    else:
        state, current = 'none', None

    m = helpers.active_membership(conn, user['id'])
    if m:
        logo_row = conn.execute('SELECT logo FROM clubs WHERE id = ?', (m['club_id'],)).fetchone()
        my_club = {"state": 'member' if m['status'] == 'Approved' else 'pending',
                   "club_id": m['club_id'], "name": m['name'], "acronym": m['acronym'],
                   "logo": logo_row['logo'] if logo_row else None,
                   "role": m['role_in_club']}
    else:
        my_club = {"state": 'none'}

    active_clubs = conn.execute(
        "SELECT COUNT(*) FROM clubs WHERE COALESCE(status, 'Active') = 'Active'").fetchone()[0]

    return {
        "layout": "member",
        "user": {"id": user['id'], "name": user['name'], "role": user['role'], "student_id": user.get('student_id')},
        "stats": {"active_clubs": active_clubs, "upcoming_events": summary['upcoming_30d']},
        "current_event": {"state": state, "event": current},
        "my_club": my_club,
        "events": [_event_card(e, today) for e in (today_events + ahead)[:6]],
    }


@dashboard_bp.route('/api/dashboard', methods=['GET'])
def get_dashboard():
    user = current_user()
    if not user:
        return jsonify({"message": "Please log in first."}), 401
    conn = get_db_connection()
    try:
        if user['role'] in ADMIN_LAYOUT_ROLES:
            return jsonify(_admin_payload(conn, user)), 200
        return jsonify(_member_payload(conn, user)), 200
    finally:
        conn.close()


@dashboard_bp.route('/api/activity', methods=['GET'])
def get_activity():
    user = current_user()
    if not user:
        return jsonify({"message": "Please log in first."}), 401
    if user['role'] not in ADMIN_LAYOUT_ROLES:
        return jsonify({"message": "Only admins and faculty can view the full activity log."}), 403
    try:
        limit = min(max(int(request.args.get('limit', 30)), 1), 50)
    except ValueError:
        limit = 30
    conn = get_db_connection()
    try:
        return jsonify(_activity(conn, limit)), 200
    finally:
        conn.close()
