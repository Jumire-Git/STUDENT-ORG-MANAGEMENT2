from flask import Blueprint, jsonify, request
from datetime import datetime
from database import get_db_connection
from mail import send_booking_status_email
from mail import verify_action_token
from permissions import current_user
import helpers



bookings_bp = Blueprint('bookings', __name__)

PHILIPPINE_HOLIDAYS = {
    # 2026 Official Philippine Holidays
    "2026-01-01": {"name": "New Year's Day", "type": "Regular Holiday"},
    "2026-02-17": {"name": "Chinese New Year", "type": "Special Non-Working Holiday"},
    "2026-02-25": {"name": "EDSA People Power Revolution Anniversary", "type": "Special Non-Working Holiday"},
    "2026-04-02": {"name": "Maundy Thursday", "type": "Regular Holiday"},
    "2026-04-03": {"name": "Good Friday", "type": "Regular Holiday"},
    "2026-04-04": {"name": "Black Saturday", "type": "Special Non-Working Holiday"},
    "2026-04-09": {"name": "Araw ng Kagitingan (Day of Valor)", "type": "Regular Holiday"},
    "2026-05-01": {"name": "Labor Day", "type": "Regular Holiday"},
    "2026-06-12": {"name": "Independence Day", "type": "Regular Holiday"},
    "2026-08-21": {"name": "Ninoy Aquino Day", "type": "Special Non-Working Holiday"},
    "2026-08-31": {"name": "National Heroes Day", "type": "Regular Holiday"},
    "2026-11-01": {"name": "All Saints' Day", "type": "Special Non-Working Holiday"},
    "2026-11-30": {"name": "Bonifacio Day", "type": "Regular Holiday"},
    "2026-12-08": {"name": "Feast of the Immaculate Conception", "type": "Special Non-Working Holiday"},
    "2026-12-25": {"name": "Christmas Day", "type": "Regular Holiday"},
    "2026-12-30": {"name": "Rizal Day", "type": "Regular Holiday"},
    "2026-12-31": {"name": "Last Day of the Year", "type": "Special Non-Working Holiday"},

    # 2027 Official Philippine Holidays
    "2027-01-01": {"name": "New Year's Day", "type": "Regular Holiday"},
    "2027-02-06": {"name": "Chinese New Year", "type": "Special Non-Working Holiday"},
    "2027-02-25": {"name": "EDSA People Power Revolution Anniversary", "type": "Special Non-Working Holiday"},
    "2027-03-25": {"name": "Maundy Thursday", "type": "Regular Holiday"},
    "2027-03-26": {"name": "Good Friday", "type": "Regular Holiday"},
    "2027-03-27": {"name": "Black Saturday", "type": "Special Non-Working Holiday"},
    "2027-04-09": {"name": "Araw ng Kagitingan (Day of Valor)", "type": "Regular Holiday"},
    "2027-05-01": {"name": "Labor Day", "type": "Regular Holiday"},
    "2027-06-12": {"name": "Independence Day", "type": "Regular Holiday"},
    "2027-08-21": {"name": "Ninoy Aquino Day", "type": "Special Non-Working Holiday"},
    "2027-08-30": {"name": "National Heroes Day", "type": "Regular Holiday"},
    "2027-11-01": {"name": "All Saints' Day", "type": "Special Non-Working Holiday"},
    "2027-11-30": {"name": "Bonifacio Day", "type": "Regular Holiday"},
    "2027-12-08": {"name": "Feast of the Immaculate Conception", "type": "Special Non-Working Holiday"},
    "2027-12-25": {"name": "Christmas Day", "type": "Regular Holiday"},
    "2027-12-30": {"name": "Rizal Day", "type": "Regular Holiday"},
    "2027-12-31": {"name": "Last Day of the Year", "type": "Special Non-Working Holiday"}
}


def _get_holiday_for_date(date_str):
    """Return holiday metadata if date_str (YYYY-MM-DD or 'Mon DD, YYYY') falls on a holiday."""
    if not date_str:
        return None
    cleaned = date_str.strip()
    for fmt in ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y"):
        try:
            iso = datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
            return PHILIPPINE_HOLIDAYS.get(iso)
        except ValueError:
            continue
    return None


def _log_booking_decision(conn, booking_id, status, actor_id=None):
    """Add 'Booking approved/denied \u2014 <venue>' to the activity feed (never breaks the real action)."""
    try:
        info = conn.execute('''
            SELECT b.user_id, v.name AS venue
            FROM bookings b LEFT JOIN venues v ON v.id = b.venue_id
            WHERE b.id = ?
        ''', (booking_id,)).fetchone()
        if not info or status not in ('Approved', 'Rejected', 'Denied'):
            return
        club = helpers.active_membership(conn, info['user_id'])
        approved = status == 'Approved'
        helpers.log_activity('booking_approved' if approved else 'booking_rejected',
                             f"Booking {'approved' if approved else 'denied'} \u2014 {info['venue'] or 'facility'}",
                             club['club_id'] if club else None, actor_id)
    except Exception as e:
        print('Activity log warning:', e)

@bookings_bp.route('/api/venues', methods=['GET'])
def get_venues():
    conn = get_db_connection()
    try:
        ensure_venue_availability_column(conn)
        venues = conn.execute('SELECT * FROM venues').fetchall()
        venues_list = [
            {
                "id": v["id"],
                "name": v["name"],
                "type": v["type"],
                "capacity": v["capacity"],
                "approver_email": v["approver_email"],
                "availability": (v["availability"] if "availability" in v.keys() and v["availability"] else "Available")
            }
            for v in venues
        ]
    finally:
        conn.close()
    return jsonify(venues_list), 200

@bookings_bp.route('/api/current-user', methods=['GET'])
def get_current_user():
    try:
        user_id = int(request.args.get('user_id', 1))
    except (ValueError, TypeError):
        user_id = 1

    conn = get_db_connection()
    try:
        user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
        if not user:
            user = conn.execute('SELECT * FROM users LIMIT 1').fetchone()
        
        if user:
            user_dict = dict(user)
            name = str(user_dict.get('name', '')).lower()
            
            if 'role' in user_dict and user_dict['role']:
                role_val = str(user_dict['role'])
            elif user_id == 1 or 'juan' in name or 'admin' in name:
                role_val = 'Admin'
            elif 'dr.' in name or 'roberto' in name or 'faculty' in name or user_dict.get('department'):
                role_val = 'Faculty'
            else:
                role_val = 'Student'
            
            user_dict['role'] = role_val
            return jsonify(user_dict), 200
        else:
            return jsonify({"error": "User not found"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()



@bookings_bp.route('/api/bookings', methods=['GET'])
def get_bookings():
    user = current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    conn = get_db_connection()
    try:
        try:
            conn.execute("ALTER TABLE bookings ADD COLUMN equipment TEXT DEFAULT ''")
            conn.commit()
        except Exception:
            pass
        # Return all campus bookings so every user's Availability Calendar shows all booked slots
        query = '''
            SELECT b.id, b.user_id, b.status, b.event_description, b.start_time, b.end_time,
                   COALESCE(b.equipment, '') as equipment,
                   v.name as venue_name, u.name as requester_name, MIN(c.name) as club_name
            FROM bookings b
            LEFT JOIN venues v ON b.venue_id = v.id
            LEFT JOIN users u ON b.user_id = u.id
            LEFT JOIN club_members cm ON u.id = cm.user_id
            LEFT JOIN clubs c ON cm.club_id = c.id
            GROUP BY b.id
            ORDER BY b.id DESC
        '''
        rows = conn.execute(query).fetchall()

        bookings_list = []
        for r in rows:
            full_start = r["start_time"] or ""
            date_str = " ".join(full_start.split()[:3]) if full_start else "Nov 2026"
            time_str = " ".join(full_start.split()[3:]) if len(full_start.split()) > 3 else "1:00 PM"

            bookings_list.append({
                "id": r["id"],
                "user_id": r["user_id"],
                "ref": f"#BK-0{r['id'] + 40}",
                "club": r["club_name"] or "Campus Club",
                "requester": r["requester_name"] or "Student Requester",
                "venue": r["venue_name"] or "Auditorium A",
                "date": date_str,
                "time": time_str,
                "purpose": r["event_description"],
                "status": r["status"],
                "equipment": r["equipment"] or "None"
            })
    finally:
        conn.close()
    return jsonify(bookings_list), 200



@bookings_bp.route('/api/bookings', methods=['POST'])
def create_booking():
    data = request.get_json() or {}
    
    venue_name = data.get('venue')
    date_val = data.get('date')
    start_time = data.get('startTime', '1:00 PM')
    end_time = data.get('endTime', '5:00 PM')
    purpose = data.get('purpose')
    user_id = data.get('userId', 1)
    
    if not venue_name or not date_val or not purpose:
        return jsonify({"error": "Missing required booking fields"}), 400

    holiday = _get_holiday_for_date(date_val)
    if holiday:
        return jsonify({
            "error": f"You cannot book on a holiday ({holiday['name']}). Please select another date."
        }), 400

    conn = get_db_connection()
    try:
        venue_row = conn.execute('SELECT id FROM venues WHERE name = ?', (venue_name,)).fetchone()
        venue_id = venue_row['id'] if venue_row else 1

        formatted_start = f"{date_val} {start_time}"
        formatted_end = f"{date_val} {end_time}"

        equipment = (data.get('equipment') or '').strip()
        try:
            conn.execute("ALTER TABLE bookings ADD COLUMN equipment TEXT DEFAULT ''")
            conn.commit()
        except Exception:
            pass
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO bookings (venue_id, user_id, event_description, start_time, end_time, status, equipment)
            VALUES (?, ?, ?, ?, ?, 'Pending', ?)
        ''', (venue_id, user_id, purpose, formatted_start, formatted_end, equipment))
        
        conn.commit()
        new_id = cursor.lastrowid

        # Fetch user info to send confirmation receipt email
        user_row = conn.execute('SELECT name, email FROM users WHERE id = ?', (user_id,)).fetchone()
        if user_row:
            booking_ref = f"#BK-0{new_id + 40}"
            send_booking_status_email(
                to_email=user_row['email'],
                recipient_name=user_row['name'],
                booking_ref=booking_ref,
                venue=venue_name,
                date_time=f"{formatted_start} to {formatted_end}",
                status="Pending",
                purpose=purpose
            )

        club = helpers.active_membership(conn, user_id)
        helpers.log_activity('booking_requested', f"Booking requested \u2014 {venue_name}",
                             club['club_id'] if club else None, user_id)

    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

    return jsonify({
        "success": True,
        "message": "Booking request submitted successfully! Confirmation receipt generated.",
        "booking_id": new_id
    }), 201

@bookings_bp.route('/api/bookings/<int:booking_id>/status', methods=['PUT'])
def update_booking_status(booking_id):
    user = current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    if user['role'] != 'admin':
        return jsonify({"error": "Only campus administrators can approve or reject facility bookings."}), 403

    data = request.get_json() or {}
    new_status = data.get('status')
    
    if new_status not in ['Approved', 'Denied', 'Rejected', 'Pending']:
        return jsonify({"error": "Invalid status"}), 400

    conn = get_db_connection()
    try:
        booking_info = conn.execute('''
            SELECT b.id, b.event_description, b.start_time,
                   v.name as venue_name, u.name as requester_name, u.email as requester_email
            FROM bookings b
            LEFT JOIN venues v ON b.venue_id = v.id
            LEFT JOIN users u ON b.user_id = u.id
            WHERE b.id = ?
        ''', (booking_id,)).fetchone()

        conn.execute('UPDATE bookings SET status = ? WHERE id = ?', (new_status, booking_id))
        conn.commit()
        _log_booking_decision(conn, booking_id, new_status, user['id'])

        if booking_info:
            try:
                booking_ref = f"#BK-0{booking_info['id'] + 40}"
                send_booking_status_email(
                    to_email=booking_info['requester_email'] or 'student@qcu.edu.ph',
                    recipient_name=booking_info['requester_name'] or 'Requester',
                    booking_ref=booking_ref,
                    venue=booking_info['venue_name'] or 'Auditorium A',
                    date_time=booking_info['start_time'] or 'Nov 2026',
                    status=new_status,
                    purpose=booking_info['event_description'] or 'Facility Reservation',
                    booking_id=booking_id
                )
            except Exception as mail_err:
                print("Email dispatch warning:", mail_err)

    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

    return jsonify({
        "success": True,
        "message": f"Booking status updated to {new_status}"
    }), 200

@bookings_bp.route('/api/bookings/email-action', methods=['GET'])
def email_action():
    """Allows approvers to Approve or Reject bookings with one click directly from Gmail."""
    token = request.args.get('token')
    if not token:
        return "<h3>Invalid or missing approval token.</h3>", 400

    data = verify_action_token(token)
    if not data:
        return "<h3>Approval link has expired or is invalid. Please use the web dashboard.</h3>", 400

    booking_id = data.get('booking_id')
    new_status = data.get('action') # 'Approved' or 'Rejected'

    conn = get_db_connection()
    try:
        booking = conn.execute('SELECT * FROM bookings WHERE id = ?', (booking_id,)).fetchone()
        if not booking:
            return "<h3>Booking request not found.</h3>", 404

        conn.execute('UPDATE bookings SET status = ? WHERE id = ?', (new_status, booking_id))
        conn.commit()
        _log_booking_decision(conn, booking_id, new_status)
    except Exception as e:
        return f"<h3>Database error: {e}</h3>", 500
    finally:
        conn.close()

    color = "#10b981" if new_status == "Approved" else "#ef4444"
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <title>Booking Action Confirmation</title>
      <style>
        body {{ font-family: Arial, sans-serif; background: #f4f6f9; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }}
        .card {{ background: white; padding: 40px; border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); text-align: center; max-width: 400px; }}
        .badge {{ font-size: 22px; font-weight: bold; color: {color}; margin-bottom: 20px; }}
        p {{ color: #334155; line-height: 1.6; }}
      </style>
    </head>
    <body>
      <div class="card">
        <div class="badge">Booking {new_status}!</div>
        <p>The facility booking request <strong>#BK-0{booking_id + 40}</strong> has been successfully <strong>{new_status.lower()}</strong> in real-time.</p>
        <p style="font-size: 12px; color: #64748b; margin-top: 20px;">You may now close this browser tab.</p>
      </div>
    </body>
    </html>
    """, 200


@bookings_bp.route('/api/holidays', methods=['GET'])
def get_holidays():
    return jsonify(PHILIPPINE_HOLIDAYS), 200


# ── Admin Venue & Equipment Management ────────────────────────
def ensure_venue_availability_column(conn):
    try:
        conn.execute("ALTER TABLE venues ADD COLUMN availability TEXT DEFAULT 'Available'")
        conn.commit()
    except Exception:
        pass

@bookings_bp.route('/api/venues', methods=['POST'])
def create_venue():
    """Admin-only: add a new venue or equipment item."""
    user = current_user()
    if not user or user['role'] != 'admin':
        return jsonify({"error": "Only administrators can add venues or equipment."}), 403

    data = request.get_json() or {}
    name = (data.get('name') or '').strip()
    vtype = (data.get('type') or 'Room').strip()
    capacity = int(data.get('capacity') or 1)
    availability = (data.get('availability') or 'Available').strip()

    if not name:
        return jsonify({"error": "Name is required."}), 400
    if vtype not in ('Room', 'Space', 'Equipment'):
        vtype = 'Room'
    if availability not in ('Available', 'Unavailable'):
        availability = 'Available'

    conn = get_db_connection()
    try:
        ensure_venue_availability_column(conn)
        cur = conn.execute(
            "INSERT INTO venues (name, type, capacity, approver_email, availability) VALUES (?, ?, ?, 'faculty@qcu.edu.ph', ?)",
            (name, vtype, capacity, availability)
        )
        conn.commit()
        return jsonify({"status": "success", "id": cur.lastrowid, "message": f"{name} added successfully!"}), 201
    finally:
        conn.close()

@bookings_bp.route('/api/venues/<int:venue_id>', methods=['PUT'])
def update_venue(venue_id):
    """Admin-only: edit venue/equipment name, type, capacity, or availability."""
    user = current_user()
    if not user or user['role'] != 'admin':
        return jsonify({"error": "Only administrators can edit venues or equipment."}), 403

    data = request.get_json() or {}
    name = (data.get('name') or '').strip()
    vtype = (data.get('type') or 'Room').strip()
    capacity = int(data.get('capacity') or 1)
    availability = (data.get('availability') or 'Available').strip()

    if not name:
        return jsonify({"error": "Name is required."}), 400

    conn = get_db_connection()
    try:
        ensure_venue_availability_column(conn)
        conn.execute(
            "UPDATE venues SET name = ?, type = ?, capacity = ?, availability = ? WHERE id = ?",
            (name, vtype, capacity, availability, venue_id)
        )
        conn.commit()
        return jsonify({"status": "success", "message": f"{name} updated successfully!"}), 200
    finally:
        conn.close()
