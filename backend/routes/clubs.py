from flask import Blueprint, jsonify, request, send_from_directory
import sqlite3
import os
import shutil
from database import get_db_connection
from permissions import current_user, club_permissions
import helpers

clubs_bp = Blueprint('clubs', __name__)

ORGS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'ORGS'))
FRONTEND_ORGS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'frontend', 'assets', 'orgs'))

@clubs_bp.route('/api/clubs/logo/<path:filename>', methods=['GET'])
def get_club_logo(filename):
    """Serves club logo image from the ORGS directory."""
    if os.path.exists(os.path.join(ORGS_DIR, filename)):
        return send_from_directory(ORGS_DIR, filename)
    if os.path.exists(os.path.join(FRONTEND_ORGS_DIR, filename)):
        return send_from_directory(FRONTEND_ORGS_DIR, filename)
    return jsonify({"error": "Logo not found"}), 404

@clubs_bp.route('/api/clubs/<int:club_id>/logo', methods=['POST'])
def upload_club_logo(club_id):
    """Allows Admin or Club Officer to upload a club logo picture directly from the modal."""
    ensure_club_columns()
    user = current_user()
    if not user:
        return jsonify({"message": "Please log in first."}), 401

    perms = club_permissions(user, club_id)
    if not perms['can_manage'] and user['role'] != 'admin':
        return jsonify({"message": "You don't have permission to edit this club."}), 403

    file = request.files.get('logo') or request.files.get('image')
    if not file or not file.filename:
        return jsonify({"error": "No image file provided."}), 400

    conn = get_db_connection()
    try:
        club = conn.execute('SELECT acronym, name FROM clubs WHERE id = ?', (club_id,)).fetchone()
        if not club:
            return jsonify({"error": "Club not found."}), 404

        acronym = (club['acronym'] or f"CLUB{club_id}").strip().replace('/', '-').replace(' ', '_')
        ext = os.path.splitext(file.filename)[1].lower()
        if not ext or ext not in ('.jpeg', '.jpg', '.png', '.webp', '.gif'):
            ext = '.jpeg'

        filename = f"{acronym}{ext}"

        os.makedirs(ORGS_DIR, exist_ok=True)
        os.makedirs(FRONTEND_ORGS_DIR, exist_ok=True)

        target_path_orgs = os.path.join(ORGS_DIR, filename)
        file.save(target_path_orgs)

        try:
            shutil.copyfile(target_path_orgs, os.path.join(FRONTEND_ORGS_DIR, filename))
        except Exception:
            pass

        conn.execute('UPDATE clubs SET logo = ? WHERE id = ?', (filename, club_id))
        conn.commit()

        helpers.log_activity('club_updated', f"Profile picture updated for {club['name']}", club_id, user['id'])

        return jsonify({
            "status": "success",
            "message": "Club profile picture uploaded and saved successfully!",
            "logo": filename,
            "url": f"/api/clubs/logo/{filename}"
        }), 200
    finally:
        conn.close()

def ensure_club_columns():
    """Self-healing: ensures clubs table has acronym, category, logo, and status columns."""
    conn = get_db_connection()
    cursor = conn.cursor()
    for col, col_type in [
        ('acronym', 'TEXT'), 
        ('category', "TEXT DEFAULT 'Technical'"), 
        ('logo', 'TEXT'),
        ('status', "TEXT DEFAULT 'Active'")
    ]:
        try:
            cursor.execute(f"ALTER TABLE clubs ADD COLUMN {col} {col_type}")
            conn.commit()
        except sqlite3.OperationalError:
            pass # Column already exists

    try:
        cursor.execute("UPDATE clubs SET acronym = 'CSSG' WHERE id = 1 AND (acronym IS NULL OR acronym = '')")
        cursor.execute("UPDATE clubs SET acronym = 'ITS' WHERE id = 2 AND (acronym IS NULL OR acronym = '')")
        conn.commit()
    except Exception:
        pass
    conn.close()

@clubs_bp.route('/api/clubs', methods=['GET'])
def get_clubs():
    ensure_club_columns()
    conn = get_db_connection()
    try:
        cm_cols = [col["name"] for col in conn.execute("PRAGMA table_info(club_members)").fetchall()]
        role_col = "role_in_club" if "role_in_club" in cm_cols else ("role" if "role" in cm_cols else None)

        if role_col:
            president_subquery = f'''
                COALESCE(
                    (SELECT u.name
                     FROM club_members cm
                     JOIN users u ON cm.user_id = u.id
                     WHERE cm.club_id = c.id
                       AND LOWER(cm.{role_col}) = 'president'
                     LIMIT 1),
                    'Unassigned'
                )
            '''
        else:
            president_subquery = "'Unassigned'"

        clubs = conn.execute(f'''
            SELECT c.id, c.name, c.acronym, c.description, c.contact_email, c.status, c.category, c.logo,
                   COALESCE(c.college, '') AS college,
                   {president_subquery} AS president_name,
                   (SELECT COUNT(*) FROM club_members cm WHERE cm.club_id = c.id AND cm.status = 'Approved') AS members_count,
                   (SELECT COUNT(*) FROM events e WHERE e.club_id = c.id) AS events_count
            FROM clubs c
        ''').fetchall()

        clubs_list = [
            {
                "id": c["id"],
                "name": c["name"],
                "acronym": c["acronym"] or c["name"][:4].upper(),
                "description": c["description"],
                "email": c["contact_email"],
                "category": c["category"] or "Academic",
                "college": c["college"] or "",
                "president": c["president_name"],
                "president_name": c["president_name"],
                "logo": c["logo"] or "CS",
                "members": c["members_count"] or 0,
                "events": c["events_count"] or 0,
                "status": c["status"] if ("status" in c.keys() and c["status"]) else "Active"
            }
            for c in clubs
        ]
    except Exception as e:
        print("Error in get_clubs:", e)
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()
    return jsonify(clubs_list), 200

@clubs_bp.route('/api/clubs', methods=['POST'])
def create_club():
    """Allows Admin to create a new club."""
    ensure_club_columns()
    user = current_user()
    if not user or user['role'] != 'admin':
        return jsonify({"message": "Only admins can create clubs."}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    acronym = (data.get('acronym') or '').strip() or name[:4].upper()
    category = (data.get('category') or 'Technical').strip()
    description = (data.get('description') or '').strip()
    contact_email = (data.get('contact_email') or '').strip()
    logo = (data.get('logo') or acronym[:2]).strip()
    president_name = (data.get('president') or '').strip()

    if not name:
        return jsonify({"message": "Club name is required."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO clubs (name, acronym, category, description, contact_email, logo)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (name, acronym, category, description, contact_email, logo))
    club_id = cursor.lastrowid

    if president_name:
        pres_user = cursor.execute('SELECT id FROM users WHERE LOWER(name) = ? OR LOWER(email) = ?', 
                                   (president_name.lower(), president_name.lower())).fetchone()
        if pres_user and helpers.other_active_club(conn, pres_user['id'], club_id):
            pres_user = None  # already belongs to another club: create the club without a president
        if pres_user:
            cursor.execute('INSERT INTO club_members (club_id, user_id, role_in_club, status) VALUES (?, ?, ?, ?)',
                           (club_id, pres_user['id'], 'President', 'Approved'))
            cursor.execute("UPDATE users SET role = 'officer' WHERE id = ? AND role = 'student'", (pres_user['id'],))

    conn.commit()
    conn.close()
    helpers.log_activity('club_created', f"New club registered \u2014 {name}", club_id, user['id'])

    return jsonify({"status": "success", "message": "Club created successfully!", "id": club_id}), 201

@clubs_bp.route('/api/clubs/<int:club_id>', methods=['GET'])
def get_club_profile(club_id):
    ensure_club_columns()
    conn = get_db_connection()
    try:
        club = conn.execute('SELECT * FROM clubs WHERE id = ?', (club_id,)).fetchone()
        if not club:
            return jsonify({"error": "Club not found"}), 404
        return jsonify(dict(club)), 200
    finally:
        conn.close()

@clubs_bp.route('/api/clubs/<int:club_id>', methods=['PATCH'])
def update_club(club_id):
    """Allows Admin or Club Manager (President) to update club details."""
    ensure_club_columns()
    user = current_user()
    if not user:
        return jsonify({"message": "Please log in first."}), 401

    perms = club_permissions(user, club_id)
    if not perms['can_manage'] and user['role'] != 'admin':
        return jsonify({"message": "You don't have permission to edit this club."}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    acronym = (data.get('acronym') or '').strip()
    category = (data.get('category') or '').strip()
    description = (data.get('description') or '').strip()
    logo = (data.get('logo') or '').strip()

    conn = get_db_connection()
    cursor = conn.cursor()
    
    current = cursor.execute('SELECT * FROM clubs WHERE id = ?', (club_id,)).fetchone()
    if not current:
        conn.close()
        return jsonify({"error": "Club not found"}), 404

    up_name = name or current['name']
    up_acronym = acronym or current['acronym'] or up_name[:4].upper()
    up_category = category or current['category'] or 'Technical'
    up_description = description if description is not None else current['description']
    up_logo = logo or current['logo'] or up_acronym[:2]

    cursor.execute('''
        UPDATE clubs
        SET name = ?, acronym = ?, category = ?, description = ?, logo = ?
        WHERE id = ?
    ''', (up_name, up_acronym, up_category, up_description, up_logo, club_id))
    conn.commit()
    conn.close()

    return jsonify({"status": "success", "message": "Club updated successfully!"}), 200

@clubs_bp.route('/api/clubs/<int:club_id>', methods=['DELETE'])
def delete_club(club_id):
    """Allows Admin to delete a club."""
    user = current_user()
    if not user or user['role'] != 'admin':
        return jsonify({"message": "Only admins can delete clubs."}), 403

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM club_members WHERE club_id = ?', (club_id,))
    cursor.execute('DELETE FROM announcements WHERE club_id = ?', (club_id,))
    cursor.execute('DELETE FROM clubs WHERE id = ?', (club_id,))
    conn.commit()
    conn.close()

    return jsonify({"status": "success", "message": "Club deleted successfully!"}), 200


# ── Announcement Endpoints ────────────────────────────────────

@clubs_bp.route('/api/announcements', methods=['GET'])
def get_all_announcements():
    """Returns all public announcements for directory and dashboard feeds."""
    conn = get_db_connection()
    try:
        rows = conn.execute('''
            SELECT a.id, a.title, a.content, a.visibility, a.created_at,
                   u.name as author_name, u.role as author_global_role,
                   c.name as club_name
            FROM announcements a
            LEFT JOIN users u ON a.user_id = u.id
            LEFT JOIN clubs c ON a.club_id = c.id
            ORDER BY a.created_at DESC
        ''').fetchall()
        return jsonify([dict(r) for r in rows]), 200
    finally:
        conn.close()

@clubs_bp.route('/api/clubs/<int:club_id>/announcements', methods=['GET'])
def get_club_announcements(club_id):
    """Returns announcements specific to a club profile page."""
    conn = get_db_connection()
    try:
        rows = conn.execute('''
            SELECT a.id, a.title, a.content, a.visibility, a.created_at,
                   u.name as author_name, u.role as author_global_role,
                   c.name as club_name
            FROM announcements a
            LEFT JOIN users u ON a.user_id = u.id
            LEFT JOIN clubs c ON a.club_id = c.id
            WHERE a.club_id = ?
            ORDER BY a.created_at DESC
        ''', (club_id,)).fetchall()
        return jsonify([dict(r) for r in rows]), 200
    finally:
        conn.close()

@clubs_bp.route('/api/clubs/<int:club_id>/announcements', methods=['POST'])
def create_club_announcement(club_id):
    """Allows officers/admins to post announcements for a club."""
    user = current_user()
    if not user:
        return jsonify({"message": "Please log in first."}), 401

    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    content = (data.get('content') or '').strip()
    visibility = (data.get('visibility') or 'members_only').strip()

    if not title or not content:
        return jsonify({"message": "Title and content are required."}), 400

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO announcements (club_id, user_id, title, content, visibility)
            VALUES (?, ?, ?, ?, ?)
        ''', (club_id, user['id'], title, content, visibility))
        conn.commit()
        ann_id = cursor.lastrowid
    except Exception as e:
        conn.rollback()
        return jsonify({"message": str(e)}), 500
    finally:
        conn.close()

    helpers.log_activity('announcement', f"Announcement posted \u2014 {title}", club_id, user['id'])
    return jsonify({"status": "success", "message": "Announcement posted successfully!", "id": ann_id}), 201


# ── Club-Specific Events Endpoint (Single Definition) ──────────

@clubs_bp.route('/api/clubs/<int:club_id>/events', methods=['GET'])
def get_club_specific_events(club_id):
    """Returns dynamic events organized by or linked to a specific club."""
    conn = get_db_connection()
    try:
        club = conn.execute('SELECT name, acronym FROM clubs WHERE id = ?', (club_id,)).fetchone()
        if not club:
            return jsonify({"error": "Club not found"}), 404
        
        club_name = club['name']
        club_acronym = club['acronym']

        rows = conn.execute('''
            SELECT e.id, e.title as name, e.description, e.start_time, e.venue, e.club_id,
                   (SELECT COUNT(*) FROM attendance a WHERE a.event_id = e.id) as registered
            FROM events e
            WHERE (e.club_id = ?) OR (e.venue = ?) OR (e.description LIKE '%' || ? || '%' OR e.description LIKE '%' || ? || '%') OR (e.title LIKE '%' || ? || '%')
            ORDER BY e.id DESC
        ''', (club_id, club_name, club_name, club_acronym, club_name)).fetchall()

        events_list = [{
            "id": r["id"],
            "name": r["name"],
            "date": r["start_time"] or "Nov 3, 2026",
            "venue": r["venue"] or "Auditorium A",
            "registered": f"{r['registered'] or 0} / 200",
            "status": "Upcoming"
        } for r in rows]
        
        return jsonify(events_list), 200
    finally:
        conn.close()


# ── Club Follow Endpoints ─────────────────────────────────────
def ensure_followers_table(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS club_followers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            club_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, club_id)
        )
    ''')
    conn.commit()

@clubs_bp.route('/api/follows', methods=['GET'])
def get_my_follows():
    """Returns the list of club IDs followed by the logged-in user."""
    user = current_user()
    if not user:
        return jsonify({"followed_club_ids": []}), 200
    conn = get_db_connection()
    try:
        ensure_followers_table(conn)
        rows = conn.execute(
            'SELECT club_id FROM club_followers WHERE user_id = ?',
            (user['id'],)
        ).fetchall()
        return jsonify({"followed_club_ids": [r['club_id'] for r in rows]}), 200
    finally:
        conn.close()

@clubs_bp.route('/api/clubs/<int:club_id>/follow', methods=['POST'])
def toggle_follow_club(club_id):
    """Toggles following a club for non-admin users."""
    user = current_user()
    if not user:
        return jsonify({"message": "Please log in first."}), 401
    if user['role'] == 'admin':
        return jsonify({"message": "Admins already receive all campus announcements."}), 400

    conn = get_db_connection()
    try:
        ensure_followers_table(conn)
        existing = conn.execute(
            'SELECT id FROM club_followers WHERE user_id = ? AND club_id = ?',
            (user['id'], club_id)
        ).fetchone()
        if existing:
            conn.execute('DELETE FROM club_followers WHERE id = ?', (existing['id'],))
            following = False
        else:
            conn.execute('INSERT INTO club_followers (user_id, club_id) VALUES (?, ?)', (user['id'], club_id))
            following = True
        conn.commit()
        rows = conn.execute('SELECT club_id FROM club_followers WHERE user_id = ?', (user['id'],)).fetchall()
        return jsonify({
            "following": following,
            "followed_club_ids": [r['club_id'] for r in rows]
        }), 200
    finally:
        conn.close()


# ── Notification Read State DB Sync ───────────────────────────
def ensure_notification_reads_table(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS notification_reads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            notif_id TEXT NOT NULL,
            read_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, notif_id)
        )
    ''')
    conn.commit()

@clubs_bp.route('/api/notifications/reads', methods=['GET'])
def get_notification_reads():
    user = current_user()
    if not user:
        return jsonify({"read_ids": []}), 200
    conn = get_db_connection()
    try:
        ensure_notification_reads_table(conn)
        rows = conn.execute('SELECT notif_id FROM notification_reads WHERE user_id = ?', (user['id'],)).fetchall()
        return jsonify({"read_ids": [r['notif_id'] for r in rows]}), 200
    finally:
        conn.close()

@clubs_bp.route('/api/notifications/reads', methods=['POST'])
def mark_notifications_read():
    user = current_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json() or {}
    ids = data.get('read_ids') or []
    conn = get_db_connection()
    try:
        ensure_notification_reads_table(conn)
        for nid in ids:
            conn.execute('INSERT OR IGNORE INTO notification_reads (user_id, notif_id) VALUES (?, ?)', (user['id'], str(nid)))
        conn.commit()
        return jsonify({"status": "success"}), 200
    finally:
        conn.close()
