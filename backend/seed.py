from werkzeug.security import generate_password_hash
from database import get_db_connection, init_db
import random
import sqlite3
from datetime import datetime, timedelta


def seed_data():
    init_db()  # Ensure tables exist before seeding
    conn = get_db_connection()
    cursor = conn.cursor()

    # Ensure events table has club_id and capacity columns if needed
    try:
        cursor.execute("ALTER TABLE events ADD COLUMN club_id INTEGER")
        conn.commit()
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE events ADD COLUMN capacity INTEGER DEFAULT 200")
        conn.commit()
    except sqlite3.OperationalError:
        pass

    # Clear existing data safely (in order of foreign key dependencies)
    cursor.execute('DELETE FROM attendance')
    cursor.execute('DELETE FROM events')
    cursor.execute('DELETE FROM bookings')
    cursor.execute('DELETE FROM venues')
    cursor.execute('DELETE FROM club_members')
    cursor.execute('DELETE FROM announcements')
    cursor.execute('DELETE FROM clubs')
    cursor.execute('DELETE FROM users')

    # 1. Insert Clubs
    cursor.execute('INSERT INTO clubs (id, name, description, contact_email) VALUES (?, ?, ?, ?)',
                   (1, "Computer Science Society of the Philippines", "CSSG is the premier organization for computer science students on campus.", "cssg@qcu.edu.ph"))
    cursor.execute('INSERT INTO clubs (id, name, description, contact_email) VALUES (?, ?, ?, ?)',
                   (2, "Information Technology Society", "The official organization for BSIT students focused on coding and tech workshops.", "itsociety@qcu.edu.ph"))

    # 2. Insert Sample Users (Carlo & Ana updated to 'officer' system role)
    users_data = [
        (1, "Carlo Reyes",   "carlo@qcu.edu.ph",  "password123", "officer", "2022-0101", "4th Year", "BS Computer Science"),
        (2, "Ana Santos",    "ana@qcu.edu.ph",    "password123", "officer", "2022-0102", "4th Year", "BS Computer Science"),
        (3, "Marco Rivera",  "marco@qcu.edu.ph",  "password123", "student", "2023-0215", "3rd Year", "BS Information Technology"),
        (4, "Lea Tan",       "lea@qcu.edu.ph",    "password123", "student", "2023-0230", "3rd Year", "BS Information Technology"),
        (5, "Paolo Dizon",   "paolo@qcu.edu.ph",  "password123", "student", "2024-0311", "2nd Year", "BS Computer Science"),
        (6, "Juan Miguel Repas", "admin@qcu.edu.ph", "admin123", "admin",  "2024-0006", "Staff", "Administration"),
        (7, "Dr. Roberto Diaz", "faculty@qcu.edu.ph", "password123", "faculty", "2024-0007", "Faculty", "Faculty of Computer Science"),
    ]

    # Add extra students so 1-80 unique attendees per event can be sampled cleanly
    first_names = ["Jhon", "Xianne", "Jimuel", "Sofia", "Ben", "Renz", "Maria", "Juan", "Kyla", "Christian", "Bea", "Joshua", "Katrina", "Miguel", "Trisha"]
    last_names = ["Cruz", "Garcia", "Lim", "Diaz", "Tan", "Ramos", "Aquino", "Santos", "Bautista", "Villanueva", "De Leon", "Pascual"]

    user_id_counter = 8
    used_ids = {"2022-0101", "2022-0102", "2023-0215", "2023-0230", "2024-0311"}

    for fn in first_names:
        for ln in last_names:
            student_id_str = f"2024-{random.randint(1000, 9999)}"
            while student_id_str in used_ids:
                student_id_str = f"2024-{random.randint(1000, 9999)}"
            used_ids.add(student_id_str)

            email_str = f"{fn.lower()}.{ln.lower()}.{user_id_counter}@qcu.edu.ph"
            users_data.append((
                user_id_counter,
                f"{fn} {ln}",
                email_str,
                "password123",
                "student",
                student_id_str,
                "2nd Year",
                "BS Information Technology"
            ))
            user_id_counter += 1

    cursor.executemany(
        'INSERT INTO users (id, name, email, password, role, student_id, year_level, course) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        [(i, n, e, generate_password_hash(pw), r, s, y, c) for i, n, e, pw, r, s, y, c in users_data]
    )

    # 3. Link Users to Clubs
    memberships = [
        (1, 1, 'President'),
        (1, 2, 'Secretary'),
        (1, 3, 'VP External'),
        (1, 4, 'Treasurer'),
        (1, 5, 'Member'),
        (2, 1, 'Member'),
        (2, 3, 'President'),
    ]
    cursor.executemany('INSERT INTO club_members (club_id, user_id, role_in_club) VALUES (?, ?, ?)', memberships)

    # 4. Insert Venues & Equipment
    venues_data = [
        (1, 'Auditorium A', 'Room', 500, 'faculty@qcu.edu.ph'),
        (2, 'MPH Room B', 'Room', 120, 'faculty@qcu.edu.ph'),
        (3, 'MPH Room C', 'Room', 80, 'faculty@qcu.edu.ph'),
        (4, 'Computer Lab 3', 'Room', 40, 'faculty@qcu.edu.ph'),
        (5, 'Campus Quadrangle', 'Space', 2000, 'faculty@qcu.edu.ph'),
        (6, 'Projector Set', 'Equipment', 4, 'faculty@qcu.edu.ph'),
        (7, 'AVR Room', 'Room', 120, 'faculty@qcu.edu.ph'),
        (8, 'Audio Equipment', 'Equipment', 10, 'faculty@qcu.edu.ph'),
    ]
    cursor.executemany(
        'INSERT INTO venues (id, name, type, capacity, approver_email) VALUES (?, ?, ?, ?, ?)',
        venues_data
    )

    # 5. Insert Sample Bookings (venue_id, user_id, event_description, start_time, end_time, status)
    bookings_data = [
        (1, 1, 'Tech Summit Keynote', 'Nov 3, 2026 1:00 PM', 'Nov 3, 2026 5:00 PM', 'Pending'),
        (3, 2, 'Workshop: PCB Design', 'Nov 5, 2026 3:00 PM', 'Nov 5, 2026 6:00 PM', 'Pending'),
        (6, 3, 'First Aid Seminar', 'Feb 5, 2027 8:00 AM', 'Feb 5, 2027 12:00 PM', 'Pending'),
        (7, 4, 'CPA Review Webinar', 'Feb 14, 2027 1:00 PM', 'Feb 14, 2027 4:00 PM', 'Approved'),
        (4, 5, 'Robot Sprint', 'Feb 20, 2027 9:00 AM', 'Feb 20, 2027 5:00 PM', 'Approved'),
    ]
    cursor.executemany(
        'INSERT INTO bookings (venue_id, user_id, event_description, start_time, end_time, status) VALUES (?, ?, ?, ?, ?, ?)',
        bookings_data
    )

    # 6. Insert Sample Events (Subsystem 3) with club_id and capacity
    cursor.execute("PRAGMA table_info(events)")
    event_cols = [col['name'] for col in cursor.fetchall()]

    events_data = [
        (1, "Tech Summit 2027", "Annual campus technology keynote and networking event.", "Carlo Reyes", "Jan 15, 2027 1:00 PM", "Auditorium A", 1, 200),
        (2, "PCB Design & IoT Workshop", "Hands-on hardware assembly and circuit board design.", "Maria Santos", "Jan 20, 2027 3:00 PM", "MPH Room C", 2, 80),
        (3, "First Aid & Emergency Seminar", "Life-saving first aid techniques and disaster preparedness.", "Ana Cruz", "Feb 5, 2027 8:00 AM", "AVR Room", 1, 100)
    ]

    if 'club_id' in event_cols and 'capacity' in event_cols:
        cursor.executemany(
            'INSERT INTO events (id, title, description, speaker, start_time, venue, club_id, capacity) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            events_data
        )
    else:
        cursor.executemany(
            'INSERT INTO events (id, title, description, speaker, start_time, venue) VALUES (?, ?, ?, ?, ?, ?)',
            [(e[0], e[1], e[2], e[3], e[4], e[5]) for e in events_data]
        )

    # 7. Randomize 1 to 80 attendees for each of the 3 events
    student_user_ids = [u[0] for u in users_data if u[4] == 'student']
    attendance_rows = []

    for event_id in [1, 2, 3]:
        attendee_count = random.randint(1, min(80, len(student_user_ids)))
        chosen_students = random.sample(student_user_ids, attendee_count)
        base_time = datetime(2027, 1, 15, 13, 0, 0)

        for uid in chosen_students:
            scanned_at = base_time + timedelta(minutes=random.randint(1, 120))
            attendance_rows.append((event_id, uid, scanned_at.strftime('%Y-%m-%d %H:%M:%S')))

    cursor.executemany(
        'INSERT INTO attendance (event_id, user_id, scanned_at) VALUES (?, ?, ?)',
        attendance_rows
    )

    conn.commit()
    conn.close()
    print("Database seeded successfully with venues, bookings, club members, and randomized attendees (1-80 per event)!")


if __name__ == '__main__':
    seed_data()