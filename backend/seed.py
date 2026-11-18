from werkzeug.security import generate_password_hash
from database import get_db_connection, init_db
import random
from datetime import datetime, timedelta

def seed_data():
    init_db()  # Ensure tables exist before seeding
    conn = get_db_connection()
    cursor = conn.cursor()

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
                   (1, "Computer Science Society", "CSSG is the premier organization for computer science students.", "cssg@qcu.edu.ph"))
    cursor.execute('INSERT INTO clubs (id, name, description, contact_email) VALUES (?, ?, ?, ?)',
                   (2, "Information Technology Society", "The official organization for BSIT students.", "itsociety@qcu.edu.ph"))
                   
    # 2. Insert Sample Users (Students & Officers to pull random attendees from)
    users_data = [
        (1, "Carlo Reyes",   "carlo@qcu.edu.ph",  "password123", "officer", "2022-0101", "4th Year", "BS Computer Science"),
        (2, "Ana Santos",    "ana@qcu.edu.ph",    "password123", "officer", "2022-0102", "4th Year", "BS Computer Science"),
        (3, "Marco Rivera",  "marco@qcu.edu.ph",  "password123", "student", "2023-0215", "3rd Year", "BS Information Technology"),
        (4, "Lea Tan",       "lea@qcu.edu.ph",    "password123", "student", "2023-0230", "3rd Year", "BS Information Technology"),
        (5, "Paolo Dizon",   "paolo@qcu.edu.ph",  "password123", "student", "2024-0311", "2nd Year", "BS Computer Science"),
        (6, "Juan Miguel Repas", "admin@qcu.edu.ph", "admin123", "admin",  None, None, None),
        (7, "Dr. Roberto Diaz", "faculty@qcu.edu.ph", "password123", "faculty", None, None, None),
    ]

    # Generate additional dummy students so we have plenty of unique IDs to randomize (e.g., 90 students total)
    first_names = ["Jhon", "Xianne", "Jimuel", "Sofia", "Ben", "Renz", "Maria", "Juan", "Kyla", "Christian", "Bea", "Joshua", "Katrina", "Miguel", "Trisha"]
    last_names = ["Cruz", "Garcia", "Lim", "Diaz", "Tan", "Ramos", "Aquino", "Santos", "Bautista", "Villanueva", "De Leon", "Pascual"]
    
    user_id_counter = 8
    for fn in first_names:
        for ln in last_names:
            student_id_str = f"2024-{random.randint(1000, 9999)}"
            email_str = f"{fn.lower()}.{ln.lower()}{random.randint(1,99)}@qcu.edu.ph"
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

    # 3. Insert Events with club_id and capacity
    events_data = [
        (1, "Tech Summit 2027", "Annual campus technology keynote.", "Carlo Reyes", "Jan 15, 2027 1:00 PM", "Auditorium A", 1, 200),
        (2, "PCB Design & IoT Workshop", "Hands-on hardware assembly.", "Maria Santos", "Jan 20, 2027 3:00 PM", "MPH Room C", 2, 80),
        (3, "First Aid & Emergency Seminar", "Life-saving first aid techniques.", "Ana Cruz", "Feb 5, 2027 8:00 AM", "AVR Room", 1, 100)
    ]
    cursor.executemany(
        'INSERT INTO events (id, title, description, speaker, start_time, venue, club_id, capacity) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        events_data
    )

    # 4. Randomly Assign 1 to 80 Attendees for EACH Event
    all_student_ids = [u[0] for u in users_data if u[4] == 'student'] # get all student user ids
    
    attendance_records = []
    for event_id in [1, 2, 3]:
        # Pick a random number of attendees between 1 and 80 (ensuring we don't pick more than available students)
        attendee_count = random.randint(1, min(80, len(all_student_ids)))
        chosen_students = random.sample(all_student_ids, attendee_count)
        
        base_time = datetime(2027, 1, 15, 13, 0, 0)
        for student_id in chosen_students:
            # Stagger check-in times randomly within 2 hours
            scanned_time = base_time + timedelta(minutes=random.randint(1, 120))
            attendance_records.append((event_id, student_id, scanned_time.strftime('%Y-%m-%d %H:%M:%S')))

    cursor.executemany(
        'INSERT INTO attendance (event_id, user_id, scanned_at) VALUES (?, ?, ?)',
        attendance_records
    )

    conn.commit()
    conn.close()
    print("Database seeded successfully with randomized attendees (1–80 per event)! 🎉")

if __name__ == '__main__':
    seed_data()