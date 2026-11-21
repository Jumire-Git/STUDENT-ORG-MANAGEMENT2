from flask import Blueprint, jsonify, request
from database import get_db_connection

directory_bp = Blueprint('directory', __name__)

@directory_bp.route('/api/clubs', methods=['GET'])
def get_clubs():
    conn = get_db_connection()
    try:
        clubs = conn.execute('''
            SELECT c.*,
                   COALESCE(
                       (SELECT u.name
                        FROM club_members cm
                        JOIN users u ON cm.user_id = u.id
                        WHERE cm.club_id = c.id
                          AND LOWER(cm.role_in_club) = 'president'
                        LIMIT 1),
                       'Unassigned'
                   ) AS president
            FROM clubs c
        ''').fetchall()
        clubs_list = []
        for club in clubs:
            d = dict(club)
            d['president_name'] = d.get('president', 'Unassigned')
            clubs_list.append(d)
        return jsonify(clubs_list), 200
    finally:
        conn.close()

@directory_bp.route('/api/clubs/<int:club_id>', methods=['GET'])
def get_club_profile(club_id):
    conn = get_db_connection()
    club = conn.execute('SELECT * FROM clubs WHERE id = ?', (club_id,)).fetchone()
    conn.close()
    
    if not club:
        return jsonify({"error": "Club not found"}), 404
        
    return jsonify(dict(club)), 200