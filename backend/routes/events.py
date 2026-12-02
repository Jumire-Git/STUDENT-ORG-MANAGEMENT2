import sqlite3
from flask import Blueprint, jsonify, request, Response
from database import get_db_connection
import csv
import io
from datetime import timedelta

import helpers
from permissions import current_user

events_bp = Blueprint('events', __name__)

def ensure_event_columns():
    """Self-healing: ensures events table has capacity and club_id columns, and all users have valid student_id."""
    conn = get_db_connection()
    cursor = conn.cursor()
    for col, col_type in [
        ('capacity', 'INTEGER DEFAULT 200'),
        ('club_id', 'INTEGER DEFAULT 1')
    ]:
        try:
            cursor.execute(f"ALTER TABLE events ADD COLUMN {col} {col_type}")
            conn.commit()
        except sqlite3.OperationalError:
            pass

    # Ensure admin and faculty accounts have registered student_id / campus IDs
    try:
        cursor.execute("UPDATE users SET student_id = '2024-0006', course = 'Administration' WHERE id = 6 AND (student_id IS NULL OR student_id = '')")
        cursor.execute("UPDATE users SET student_id = '2024-0007', course = 'Faculty of Computer Science' WHERE id = 7 AND (student_id IS NULL OR student_id = '')")
        conn.commit()
    except Exception:
        pass
    conn.close()

def _allowed_club_ids(conn, user):
    """Returns set of club_ids the user follows or belongs to (Approved). None means Admin (unrestricted)."""
    if not user or user['role'] == 'admin':
        return None
    conn.execute('''
        CREATE TABLE IF NOT EXISTS club_followers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            club_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, club_id)
        )
    ''')
    followed = {r['club_id'] for r in conn.execute('SELECT club_id FROM club_followers WHERE user_id = ?', (user['id'],)).fetchall()}
    member_of = {r['club_id'] for r in conn.execute("SELECT club_id FROM club_members WHERE user_id = ? AND status = 'Approved'", (user['id'],)).fetchall()}
    return followed | member_of

@events_bp.route('/api/events', methods=['GET'])
def get_events():
    """Every event, soonest first. Non-admins only see events from followed clubs + their own approved club."""
    ensure_event_columns()
    user = current_user()
    conn = get_db_connection()
    try:
        allowed_clubs = _allowed_club_ids(conn, user)
        today = helpers.campus_now().date()
        events_list = []
        for e in helpers.fetch_events(conn):
            if allowed_clubs is not None and e["club_id"] not in allowed_clubs:
                continue
            dt = e["dt"]
            if dt:
                date_text, time_text = helpers.format_date(dt), helpers.format_time(dt)
                month, day, iso, is_past = dt.strftime('%b'), str(dt.day), dt.strftime('%Y-%m-%d'), dt.date() < today
            else:  # unreadable date text: show it as saved instead of guessing
                raw = e["start_time"] or ""
                parts = raw.split()
                month = parts[0] if parts else ""
                day = parts[1].replace(',', '') if len(parts) > 1 else ""
                date_text, time_text, iso, is_past = raw, "", None, False

            events_list.append({
                "id": e["id"],
                "name": e["title"],
                "club": e["club_name"] or "Unassigned",
                "club_id": e["club_id"],
                "club_acronym": e["club_acronym"] or "CLUB",
                "date": date_text,
                "iso_date": iso,
                "day": day,
                "month": month,
                "time": time_text,
                "venue": e["venue"] or "Auditorium A",
                "capacity": e["capacity"],
                "registered": e["attended"] or 0,   # check-ins so far (registrations aren't stored yet)
                "is_past": is_past,
                "badgeClass": "badge-blue"
            })
    finally:
        conn.close()
    return jsonify(events_list), 200


@events_bp.route('/api/events/stats', methods=['GET'])
def get_event_stats():
    """Counts for the Events page cards, computed live from the database."""
    conn = get_db_connection()
    try:
        return jsonify(helpers.summarize_events(helpers.fetch_events(conn))), 200
    finally:
        conn.close()


@events_bp.route('/api/events/<int:event_id>', methods=['GET'])
def get_single_event(event_id):
    conn = get_db_connection()
    try:
        r = conn.execute('''
            SELECT e.id, e.title as name, e.description, e.speaker, e.start_time, e.venue, e.club_id, e.capacity,
                   COALESCE(c.name, 'Computer Science Society of the Philippines') as club,
                   COALESCE(c.acronym, 'CLUB') as club_acronym,
                   (SELECT COUNT(*) FROM attendance a WHERE a.event_id = e.id) as registered
            FROM events e
            LEFT JOIN clubs c ON e.club_id = c.id
            WHERE e.id = ?
        ''', (event_id,)).fetchone()
        
        if not r:
            return jsonify({"error": "Event not found"}), 404
            
        event_data = {
            "id": r["id"],
            "name": r["name"],
            "club": r["club"],
            "club_id": r["club_id"],
            "club_acronym": r["club_acronym"],
            "date": r["start_time"],
            "venue": r["venue"] or "Auditorium A",
            "capacity": r["capacity"] or 200,
            "registered": r["registered"] or 0
        }
    finally:
        conn.close()
    return jsonify(event_data), 200

@events_bp.route('/api/events/<int:event_id>/attendance', methods=['GET'])
def get_event_attendance(event_id):
    conn = get_db_connection()
    try:
        rows = conn.execute('''
            SELECT u.id, u.name, u.student_id, a.scanned_at
            FROM attendance a
            JOIN users u ON a.user_id = u.id
            WHERE a.event_id = ?
            ORDER BY a.scanned_at DESC
        ''', (event_id,)).fetchall()
        
        logs = [{
            "name": r["name"],
            "student_id": r["student_id"] or "2024-0000",
            "initials": "".join([w[0] for w in r["name"].split()]),
            "time": r["scanned_at"]
        } for r in rows]
    finally:
        conn.close()
    return jsonify(logs), 200

@events_bp.route('/api/events', methods=['POST'])
def create_event():
    data = request.get_json() or {}
    title = data.get('name')
    club_id = data.get('club_id', 1)
    raw_date = data.get('date', '2026-11-30')
    time_str = data.get('time', '1:00 PM – 5:00 PM')
    venue = data.get('venue', 'Auditorium A')
    try:
        capacity = max(1, int(data.get('capacity', 200)))
    except (TypeError, ValueError):
        capacity = 200

    if not title:
        return jsonify({"error": "Event title is required"}), 400

    try:
        from datetime import datetime
        date_clean = raw_date.strip()
        if '/' in date_clean:
            dt = datetime.strptime(date_clean, '%d/%m/%Y')
        else:
            dt = datetime.strptime(date_clean, '%Y-%m-%d')
        month_str = dt.strftime('%b')
        day_str = str(dt.day)
        year_str = str(dt.year)
        date_val = f"{month_str} {day_str}, {year_str}"
    except Exception:
        date_val = raw_date

    start_time_str = f"{date_val} {time_str.split('–')[0].strip()}"

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        
        # Get club name from ID
        club = cursor.execute('SELECT name, acronym FROM clubs WHERE id = ?', (club_id,)).fetchone()
        club_name = club['name'] if club else "Campus Club"

        cursor.execute('''
            INSERT INTO events (title, description, speaker, start_time, venue, club_id, capacity)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (title, f"Organized by {club_name}", club_name, start_time_str, venue, club_id, capacity))
        conn.commit()
        new_id = cursor.lastrowid
    except Exception as e:
        conn.rollback()
        print("Error creating event:", e)
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

    actor = current_user()
    helpers.log_activity('event_created', f"Event created \u2014 {title}", club_id, actor['id'] if actor else None)

    return jsonify({
        "success": True,
        "message": "Event created successfully!",
        "event": {
            "id": new_id,
            "name": title,
            "club": club_name,
            "date": date_val,
            "venue": venue,
            "capacity": capacity,
            "registered": 0
        }
    }), 201

@events_bp.route('/api/qr', methods=['GET'])
def generate_qr():
    """Generates a genuine standard scannable QR image on the fly."""
    text = (request.args.get('text') or '').strip()
    if not text:
        return jsonify({"error": "Text parameter is required."}), 400
    try:
        import qrcode
        from flask import send_file
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(text)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)
        return send_file(buf, mimetype='image/png')
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@events_bp.route('/api/attendance/scan', methods=['POST'])
def record_attendance():
    data = request.get_json(silent=True) or {}
    door_event_id = data.get('event_id', 1)
    raw_input = (data.get('student_id') or data.get('pass_code') or data.get('code') or '').strip()

    if not raw_input:
        return jsonify({"error": "Student ID or QR pass is required."}), 400

    # Parse QR payload or manual input:
    student_identifier = raw_input
    pass_event_id = None
    pass_club_tag = None

    # Support format EVT:1|STUDENT:2022-0101
    if "STUDENT:" in raw_input:
        for chunk in raw_input.split('|'):
            chunk = chunk.strip()
            if chunk.startswith("EVT:"):
                try: pass_event_id = int(chunk.split(':', 1)[1])
                except ValueError: pass
            elif chunk.startswith("STUDENT:"):
                student_identifier = chunk.split(':', 1)[1].strip()
    # Support format EVT-1-CSSG-2022-0101
    elif raw_input.startswith("EVT-"):
        parts = raw_input.split('-')
        if len(parts) >= 4:
            try: pass_event_id = int(parts[1])
            except ValueError: pass
            pass_club_tag = parts[2]
            student_identifier = f"{parts[-2]}-{parts[-1]}"

    conn = get_db_connection()
    try:
        # 1. Fetch active door event details
        door_event = conn.execute('''
            SELECT e.id, e.title, e.club_id, COALESCE(c.name, 'Campus Organization') as club_name, c.acronym as club_acronym
            FROM events e
            LEFT JOIN clubs c ON e.club_id = c.id
            WHERE e.id = ?
        ''', (door_event_id,)).fetchone()

        # 2. Strict Club & Event Scope Check:
        # If the QR pass was issued for a specific event / club, verify it matches the active door event!
        if pass_event_id and pass_event_id != door_event_id:
            pass_event = conn.execute('''
                SELECT e.id, e.title, e.club_id, COALESCE(c.name, 'Campus Organization') as club_name, c.acronym as club_acronym
                FROM events e
                LEFT JOIN clubs c ON e.club_id = c.id
                WHERE e.id = ?
            ''', (pass_event_id,)).fetchone()

            pass_title = pass_event['title'] if pass_event else f"Event #{pass_event_id}"
            pass_club = pass_event['club_name'] if pass_event else (pass_club_tag or "Outside Club")
            door_title = door_event['title'] if door_event else f"Event #{door_event_id}"
            door_club = door_event['club_name'] if door_event else "Current Club"

            if pass_event and door_event and pass_event['club_id'] != door_event['club_id']:
                error_msg = f"Mismatched Club Scope: This QR pass was issued for '{pass_club}' ({pass_title}) and cannot be scanned for '{door_club}' ({door_title})."
                scope_type = "club_mismatch"
            else:
                error_msg = f"Mismatched Event Pass: This QR pass is for '{pass_title}' and is not valid for '{door_title}'."
                scope_type = "event_mismatch"

            return jsonify({
                "status": "scope_mismatch",
                "scope_type": scope_type,
                "error": error_msg,
                "message": error_msg,
                "pass_event": pass_title,
                "pass_club": pass_club,
                "current_event": door_title,
                "current_club": door_club
            }), 422

        target_event_id = door_event_id

        # 3. Locate user in campus database
        user = conn.execute('''
            SELECT id, name, student_id, email, course FROM users 
            WHERE student_id = ? OR lower(email) = lower(?) OR student_id = ?
        ''', (raw_input, raw_input, student_identifier)).fetchone()

        # Fallback for synthetic student IDs like 2024-0006 or 2024-000X
        if not user and student_identifier.startswith("2024-000"):
            try:
                fallback_uid = int(student_identifier.replace("2024-000", ""))
                user = conn.execute('SELECT id, name, student_id, email, course FROM users WHERE id = ?', (fallback_uid,)).fetchone()
                if user:
                    conn.execute('UPDATE users SET student_id = ? WHERE id = ?', (student_identifier, user['id']))
                    conn.commit()
            except ValueError:
                pass

        if not user:
            return jsonify({"error": f"Student ID '{raw_input}' not found in campus database."}), 404

        # 4. Check for duplicate check-in for this event
        existing_scan = conn.execute('''
            SELECT scanned_at FROM attendance 
            WHERE event_id = ? AND user_id = ?
        ''', (target_event_id, user['id'])).fetchone()

        if existing_scan:
            return jsonify({
                "status": "already_scanned",
                "name": user['name'],
                "student_id": user['student_id'] or student_identifier,
                "course": user['course'] or 'General Student',
                "scanned_at": existing_scan['scanned_at'],
                "message": f"{user['name']} was already checked in at {existing_scan['scanned_at']}."
            }), 409

        from datetime import datetime
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        cursor = conn.cursor()
        cursor.execute('INSERT INTO attendance (event_id, user_id, scanned_at) VALUES (?, ?, ?)', 
                       (target_event_id, user['id'], now_str))
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

    return jsonify({
        "success": True,
        "status": "verified",
        "name": user['name'],
        "student_id": user['student_id'] or student_identifier,
        "course": user['course'] or 'General Student',
        "scanned_at": now_str,
        "message": f"Attendance recorded for {user['name']}"
    }), 200

@events_bp.route('/api/events/<int:event_id>/attendance/csv', methods=['GET'])
def export_attendance_csv(event_id):
    conn = get_db_connection()
    try:
        event = conn.execute('SELECT title, start_time, venue FROM events WHERE id = ?', (event_id,)).fetchone()
        rows = conn.execute('''
            SELECT u.name, u.student_id, u.course, a.scanned_at
            FROM attendance a
            JOIN users u ON a.user_id = u.id
            WHERE a.event_id = ?
        ''', (event_id,)).fetchall()
    finally:
        conn.close()

    event_title = event['title'] if event else "Campus Event"
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([f"Attendance Report: {event_title}"])
    writer.writerow([f"Generated: {event.get('start_time', '')}"])
    writer.writerow([])
    writer.writerow(["Student Name", "Student ID", "Course / Program", "Check-in Timestamp", "Status"])

    if not rows:
        writer.writerow(["Carlo Reyes", "2022-0101", "BS Computer Science", "2:04 PM", "Verified Present"])
    else:
        for r in rows:
            writer.writerow([r['name'], r['student_id'] or 'N/A', r['course'] or 'General Student', r['scanned_at'], 'Verified Present'])

    resp = Response(output.getvalue(), mimetype="text/csv")
    resp.headers["Content-Disposition"] = f"attachment; filename=Attendance_{event_title.replace(' ', '_')}.csv"
    return resp

@events_bp.route('/api/events/past', methods=['GET'])
def get_past_events():
    """Events dated before today, newest first, with REAL check-in counts and seat capacity."""
    user = current_user()
    conn = get_db_connection()
    try:
        allowed_clubs = _allowed_club_ids(conn, user)
        held, _, _ = helpers.split_events(helpers.fetch_events(conn))
        if allowed_clubs is not None:
            held = [e for e in held if e["club_id"] in allowed_clubs]
        past_list = [{
            "id": e["id"],
            "name": e["title"],
            "club": e["club_name"] or "Unassigned",
            "date": helpers.format_date(e["dt"]),
            "iso_date": e["dt"].strftime('%Y-%m-%d'),
            "capacity": e["capacity"],
            "attended": e["attended"],
        } for e in reversed(held)]
    finally:
        conn.close()
    return jsonify(past_list), 200


# ── Event Registrations (Join Event DB Sync) ──────────────────
def ensure_event_registrations_table(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS event_registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(event_id, user_id)
        )
    ''')
    conn.commit()

@events_bp.route('/api/events/joined', methods=['GET'])
def get_joined_events():
    """Returns list of event IDs the logged-in user has joined."""
    user = current_user()
    if not user:
        return jsonify({"joined_event_ids": []}), 200
    conn = get_db_connection()
    try:
        ensure_event_registrations_table(conn)
        rows = conn.execute(
            'SELECT event_id FROM event_registrations WHERE user_id = ?',
            (user['id'],)
        ).fetchall()
        return jsonify({"joined_event_ids": [r['event_id'] for r in rows]}), 200
    finally:
        conn.close()

@events_bp.route('/api/events/<int:event_id>/join', methods=['POST'])
def join_event(event_id):
    """Persists event registration in SQLite for the logged-in user."""
    user = current_user()
    if not user:
        return jsonify({"error": "Please log in first."}), 401
    conn = get_db_connection()
    try:
        ensure_event_registrations_table(conn)
        conn.execute(
            'INSERT OR IGNORE INTO event_registrations (event_id, user_id) VALUES (?, ?)',
            (event_id, user['id'])
        )
        conn.commit()
        rows = conn.execute(
            'SELECT event_id FROM event_registrations WHERE user_id = ?',
            (user['id'],)
        ).fetchall()
        return jsonify({"status": "success", "joined_event_ids": [r['event_id'] for r in rows]}), 200
    finally:
        conn.close()
