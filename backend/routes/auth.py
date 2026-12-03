from flask import Blueprint, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash
from database import get_db_connection
from permissions import make_token, current_user

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/api/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''

    conn = get_db_connection()
    try:
        user = conn.execute('SELECT * FROM users WHERE lower(email) = ?', (email,)).fetchone()
    finally:
        conn.close()

    # Passwords are stored hashed, so compare with check_password_hash (never in SQL)
    if not user or not check_password_hash(user['password'], password):
        return jsonify({"error": "Invalid email or password"}), 401

    return jsonify({
        "status": "success",
        "message": "Login successful",
        "token": make_token(user['id']),
        "user": {
            "id": user['id'],
            "name": user['name'],
            "email": user['email'],
            "role": user['role'],
            "student_id": user['student_id'] if 'student_id' in user.keys() else None
        }
    }), 200


@auth_bp.route('/api/register', methods=['POST'])
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    student_id = (data.get('student_id') or '').strip()
    year_level = (data.get('year_level') or '1st Year').strip()
    course = (data.get('course') or 'BS Information Technology').strip()

    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required"}), 400

    conn = get_db_connection()
    try:
        existing = conn.execute('SELECT id FROM users WHERE lower(email) = ?', (email,)).fetchone()
        if existing:
            return jsonify({"error": "Email is already registered"}), 400

        hashed_password = generate_password_hash(password)
        
        # New accounts default strictly to 'student' role
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO users (name, email, password, role, student_id, year_level, course)
            VALUES (?, ?, ?, 'student', ?, ?, ?)
        ''', (name, email, hashed_password, student_id, year_level, course))
        conn.commit()
    finally:
        conn.close()

    return jsonify({"status": "success", "message": "Account created successfully! You can now sign in."}), 201


@auth_bp.route('/api/me', methods=['GET'])
def me():
    """Lets the frontend check that its saved token is still valid, including approved club membership."""
    user = current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401
    user_data = dict(user)
    conn = get_db_connection()
    try:
        row = conn.execute('''
            SELECT cm.club_id, cm.role_in_club, cm.joined_at, c.name AS club_name
            FROM club_members cm
            JOIN clubs c ON cm.club_id = c.id
            WHERE cm.user_id = ? AND cm.status = 'Approved'
            LIMIT 1
        ''', (user['id'],)).fetchone()
        if row:
            user_data['club_id'] = row['club_id']
            user_data['club_name'] = row['club_name']
            user_data['role_in_club'] = row['role_in_club']
            user_data['club_joined_at'] = row['joined_at']
        else:
            user_data['club_id'] = None
            user_data['club_name'] = None
            user_data['role_in_club'] = None
            user_data['club_joined_at'] = None
    finally:
        conn.close()
    return jsonify({"user": user_data}), 200


@auth_bp.route('/api/change-password', methods=['POST'])
def change_password():
    """Allows the logged-in user to change their password after verifying the current one."""
    user = current_user()
    if not user:
        return jsonify({"error": "Please log in first."}), 401

    data = request.get_json() or {}
    current_pw = data.get('current_password') or ''
    new_pw = data.get('new_password') or ''

    if not current_pw or not new_pw:
        return jsonify({"error": "Current password and new password are required."}), 400
    if len(new_pw) < 6:
        return jsonify({"error": "New password must be at least 6 characters."}), 400

    conn = get_db_connection()
    try:
        row = conn.execute('SELECT password FROM users WHERE id = ?', (user['id'],)).fetchone()
        if not row or not check_password_hash(row['password'], current_pw):
            return jsonify({"error": "Current password is incorrect."}), 400

        conn.execute(
            'UPDATE users SET password = ? WHERE id = ?',
            (generate_password_hash(new_pw), user['id'])
        )
        conn.commit()
        return jsonify({"status": "success", "message": "Password updated successfully!"}), 200
    finally:
        conn.close()
