import sqlite3
import random
from datetime import datetime, timedelta, timezone
from werkzeug.security import generate_password_hash
from database import get_db_connection, init_db


def seed_data():
    init_db()  # Ensure tables exist before seeding
    conn = get_db_connection()
    cursor = conn.cursor()

    # Clear existing data safely (in order of foreign key dependencies)
    cursor.execute('DELETE FROM activity_log')
    cursor.execute('DELETE FROM attendance')
    cursor.execute('DELETE FROM events')
    cursor.execute('DELETE FROM bookings')
    cursor.execute('DELETE FROM venues')
    cursor.execute('DELETE FROM club_members')
    cursor.execute('DELETE FROM announcements')
    cursor.execute('DELETE FROM clubs')
    cursor.execute('DELETE FROM users')

    # 1. Insert 27 Campus Clubs (Academic & Non-Academic)
    clubs_data = [
        (1, "Computer Science Society of the Philippines", "CSSG", "Academic / Technical", "CSSG is the premier organization for computer science students on campus.", "cssg@qcu.edu.ph", "CS"),
        (2, "Information Technology Society", "ITS", "Academic / Technical", "The official organization for BSIT students focused on coding and tech workshops.", "itsociety@qcu.edu.ph", "IT"),
        (3, "Young Entrepreneurs' Society", "YES", "Academic / Business", "Fostering innovation, entrepreneurship, leadership, and startup culture.", "yes@qcu.edu.ph", "YE"),
        (4, "Junior Philippine Institute of Accountants", "JPIA", "Academic / Accountancy", "Dedicated to academic excellence, leadership, and professional ethics in accountancy.", "jpia@qcu.edu.ph", "JP"),
        (5, "Junior Management Accountant Executives", "JMAEX", "Academic / Management", "Empowering future financial leaders, analysts, and strategic management accountants.", "jmaex@qcu.edu.ph", "JM"),
        (6, "League of Excellent Students in Information Technology", "LESIT", "Academic / Technical", "Advancing IT technical competence, software design, and peer collaboration.", "lesit@qcu.edu.ph", "LS"),
        (7, "Synergy of Young Visionary Students in Information System", "SYVSIS", "Academic / Technical", "Bridging business solutions and information systems architecture.", "syvsis@qcu.edu.ph", "SY"),
        (8, "Junior Philippine Computer Society", "JPCS", "Academic / Technical", "Connecting future computing professionals through developer summits and seminars.", "jpcs@qcu.edu.ph", "PC"),
        (9, "Eduk Club", "EDUK", "Academic / Education", "Inspiring student teachers and future educators with innovative pedagogies.", "eduk@qcu.edu.ph", "ED"),
        (10, "Philippine Institute of Industrial Engineering - Operations Research Society of the Philippines", "PIIE-ORSP", "Academic / Engineering", "Optimizing industrial operations, human factors, systems, and ergonomics.", "piie.orsp@qcu.edu.ph", "IE"),
        (11, "Institute of Electronic Engineering of the Philippines", "IECEP", "Academic / Engineering", "Advancing electronics, telecommunications, and digital circuit engineering.", "iecep@qcu.edu.ph", "EC"),
        (12, "Institute of Computer Engineers of the Philippines", "ICPEP", "Academic / Engineering", "Empowering computer engineers in robotics, computer architecture, and embedded tech.", "icpep@qcu.edu.ph", "CP"),
        (13, "Institute of Electrical Engineering of the Philippines", "IIEE", "Academic / Engineering", "Dedicated to power systems, clean energy, and modern electrical engineering.", "iiee@qcu.edu.ph", "EE"),
        (14, "Institute of Integrated Electrical Engineers QCU Student Chapter", "IIEE-QCUSC", "Academic / Engineering", "University chapter driving electrical design, safety protocols, and student innovation.", "iiee.qcusc@qcu.edu.ph", "SC"),
        (15, "Supreme Student Council", "SSC", "Non-Academic / Student Governance", "The university supreme student government serving student rights, welfare, and representation.", "ssc@qcu.edu.ph", "SC"),
        (16, "Tanghalan Quezon City University", "TQCU", "Non-Academic / Arts & Theater", "The flagship theater guild staging dramatic productions and cultural storytelling.", "tqcu@qcu.edu.ph", "TQ"),
        (17, "Creative Student Society", "CSS", "Non-Academic / Creative Arts", "Creative community of multimedia designers, graphic artists, and digital visual creators.", "css@qcu.edu.ph", "CS"),
        (18, "Amazon Web Services Cloud Club", "AWS", "Technical / Cloud", "Building cloud architectures, microservices, and fostering AWS certifications.", "awscloud@qcu.edu.ph", "AW"),
        (19, "Kalayaan Dance Community", "KDC", "Non-Academic / Dance", "Vibrant dance group showcasing urban hip-hop, contemporary, and cheer choreography.", "kdc@qcu.edu.ph", "KD"),
        (20, "GEN Z Learners", "GENZ", "Non-Academic / Special Interest", "Promoting collaborative study groups, digital learning tools, and student growth.", "genz@qcu.edu.ph", "GZ"),
        (21, "Kyusi E-Sports Community", "KEC", "Non-Academic / Gaming", "University community dedicated to competitive esports, streaming, and game development.", "kec@qcu.edu.ph", "KE"),
        (22, "Kyusi Cosplay Community", "KCC", "Non-Academic / Special Interest", "Celebration of cosplay craftsmanship, prop design, and anime gaming fandom.", "kcc@qcu.edu.ph", "KC"),
        (23, "ISKOLAR COUNCIL", "IC", "Non-Academic / Advocacy", "Leadership body of academic scholars organizing campus tutoring and outreach.", "iskolar.council@qcu.edu.ph", "IC"),
        (24, "Youth on the Rock", "YTR", "Non-Academic / Faith & Fellowship", "Campus faith fellowship inspiring character development, faith, and youth values.", "ytr@qcu.edu.ph", "YR"),
        (25, "PEER COUNSELORS", "PC", "Non-Academic / Guidance & Counseling", "Student wellness advocates promoting mental health, active listening, and guidance.", "peercounselors@qcu.edu.ph", "PC"),
        (26, "TIMES PUBLICATION", "TP", "Non-Academic / Journalism & Media", "The official campus paper reporting student stories, journalism, and opinions.", "timespublication@qcu.edu.ph", "TP"),
        (27, "Jade Cultural Society", "JCS", "Non-Academic / Cultural Heritage", "Exploring Asian heritage, languages, cultural exchange, and international arts.", "jcs@qcu.edu.ph", "JC"),
    ]

    import os
    orgs_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'ORGS'))

    resolved_clubs = []
    for cid, name, acronym, category, desc, email, default_logo in clubs_data:
        logo_file = None
        for candidate in [acronym, acronym.split('-')[0]]:
            for ext in ['.jpeg', '.jpg', '.png', '.webp']:
                if os.path.exists(os.path.join(orgs_dir, f"{candidate}{ext}")):
                    logo_file = f"{candidate}{ext}"
                    break
            if logo_file:
                break
        resolved_clubs.append((cid, name, acronym, category, desc, email, logo_file or default_logo))

    cursor.executemany(
        'INSERT INTO clubs (id, name, acronym, category, description, contact_email, logo, status) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, "Active")',
        resolved_clubs
    )

    # 2. Insert Core Users & Generated Students
    # Pre-compute password hashes for super-fast database initialization
    pw_hash_student = generate_password_hash("password123")
    pw_hash_admin = generate_password_hash("admin123")

    users_data = [
        (1, "Carlo Reyes",   "carlo@qcu.edu.ph",  pw_hash_student, "officer", "2022-0101", "4th Year", "BS Computer Science"),
        (2, "Ana Santos",    "ana@qcu.edu.ph",    pw_hash_student, "officer", "2022-0102", "4th Year", "BS Computer Science"),
        (3, "Marco Rivera",  "marco@qcu.edu.ph",  pw_hash_student, "officer", "2023-0215", "3rd Year", "BS Information Technology"),
        (4, "Lea Tan",       "lea@qcu.edu.ph",    pw_hash_student, "officer", "2023-0230", "3rd Year", "BS Information Technology"),
        (5, "Paolo Dizon",   "paolo@qcu.edu.ph",  pw_hash_student, "student", "2024-0311", "2nd Year", "BS Computer Science"),
        (6, "Juan Miguel Repas", "admin@qcu.edu.ph", pw_hash_admin,   "admin",   "2024-0006", "Staff", "Administration"),
        (7, "Dr. Roberto Diaz",  "faculty@qcu.edu.ph", pw_hash_student, "faculty", "2024-0007", "Faculty", "Faculty of Computer Science"),
    ]

    first_names = [
        "Jhon", "Xianne", "Jimuel", "Sofia", "Ben", "Renz", "Maria", "Juan", "Kyla", "Christian",
        "Bea", "Joshua", "Katrina", "Miguel", "Trisha", "Lance", "Alyssa", "Daniel", "Erika", "Gabriel",
        "Hannah", "Ian", "Jasmine", "Kevin", "Louise", "Nathan", "Patricia", "Rafael", "Stephanie", "Vincent"
    ]
    last_names = [
        "Cruz", "Garcia", "Lim", "Diaz", "Tan", "Ramos", "Aquino", "Santos", "Bautista", "Villanueva",
        "De Leon", "Pascual", "Navarro", "Mercado", "Del Rosario", "Mendoza", "Castillo", "Flores"
    ]

    user_id_counter = 8
    used_ids = {"2022-0101", "2022-0102", "2023-0215", "2023-0230", "2024-0311", "2024-0006", "2024-0007"}

    courses = [
        "BS Computer Science", "BS Information Technology", "BS Information Systems",
        "BS Business Administration", "BS Accountancy", "BS Management Accounting",
        "BS Industrial Engineering", "BS Electronics Engineering", "BS Computer Engineering",
        "Bachelor of Early Childhood Education"
    ]
    year_levels = ["1st Year", "2nd Year", "3rd Year", "4th Year"]

    # Generate enough students to assign 8 dedicated members per club (27 * 8 = 216), plus extra unassigned students
    for fn in first_names:
        for ln in last_names:
            if user_id_counter > 300:
                break
            student_id_str = f"2024-{random.randint(1000, 9999)}"
            while student_id_str in used_ids:
                student_id_str = f"2024-{random.randint(1000, 9999)}"
            used_ids.add(student_id_str)

            email_str = f"{fn.lower()}.{ln.lower()}.{user_id_counter}@qcu.edu.ph"
            users_data.append((
                user_id_counter,
                f"{fn} {ln}",
                email_str,
                pw_hash_student,
                "student",
                student_id_str,
                random.choice(year_levels),
                random.choice(courses)
            ))
            user_id_counter += 1

    cursor.executemany(
        'INSERT INTO users (id, name, email, password, role, student_id, year_level, course) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        users_data
    )

    # 3. Dedicated 8 Members per Club with realistic leadership roles
    # 27 clubs x 8 = 216 unique student members (preserving one active club per person constraint)
    CLUB_ROLES = [
        'President',
        'Vice President',
        'Secretary',
        'Treasurer',
        'Auditor',
        'Public Relations Officer',
        'Member',
        'Member'
    ]

    # Pre-allocated pools for Club 1 and Club 2 to keep core officers
    club1_members = [
        (1, 1, 'President'),
        (1, 8, 'Vice President'),
        (1, 2, 'Secretary'),
        (1, 9, 'Treasurer'),
        (1, 10, 'Auditor'),
        (1, 11, 'Public Relations Officer'),
        (1, 5, 'Member'),
        (1, 12, 'Member'),
    ]

    club2_members = [
        (2, 3, 'President'),
        (2, 13, 'Vice President'),
        (2, 4, 'Secretary'),
        (2, 14, 'Treasurer'),
        (2, 15, 'Auditor'),
        (2, 16, 'Public Relations Officer'),
        (2, 17, 'Member'),
        (2, 18, 'Member'),
    ]

    memberships = club1_members + club2_members
    assigned_user_ids = {u for _, u, _ in memberships}

    # Available student candidate IDs for Clubs 3 to 27 (excluding admin=6 and faculty=7)
    available_students = [
        u[0] for u in users_data
        if u[0] not in assigned_user_ids and u[4] not in ('admin', 'faculty')
    ]

    student_idx = 0
    for club_id in range(3, 28):
        for role_in_club in CLUB_ROLES:
            cand_user_id = available_students[student_idx]
            student_idx += 1
            memberships.append((club_id, cand_user_id, role_in_club))

    cursor.executemany(
        'INSERT INTO club_members (club_id, user_id, role_in_club, status) VALUES (?, ?, ?, "Approved")',
        memberships
    )

    # Update system role to 'officer' for users holding leadership positions
    officer_user_ids = [uid for _, uid, role in memberships if role != 'Member']
    cursor.execute(
        f"UPDATE users SET role = 'officer' WHERE id IN ({','.join(map(str, officer_user_ids))})"
    )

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

    # 5. Insert Sample Bookings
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

    # 6. Insert Sample Events with club_id and capacity
    events_data = [
        (1, "Tech Summit 2027", "Annual campus technology keynote and networking event.", "Carlo Reyes", "Jan 15, 2027 1:00 PM", "Auditorium A", 1, 200),
        (2, "PCB Design & IoT Workshop", "Hands-on hardware assembly and circuit board design.", "Maria Santos", "Jan 20, 2027 3:00 PM", "MPH Room C", 2, 80),
        (3, "First Aid & Emergency Seminar", "Life-saving first aid techniques and disaster preparedness.", "Ana Cruz", "Feb 5, 2027 8:00 AM", "AVR Room", 1, 100),
        (4, "Hackathon 2026", "24-hour campus coding challenge.", "Carlo Reyes", "Dec 9, 2026 9:00 AM", "Auditorium A", 1, 200),
        (5, "Git & GitHub Workshop", "Hands-on version control for beginners.", "Marco Rivera", "Dec 14, 2026 1:00 PM", "MPH Room C", 2, 80),
        (6, "Year-End Tech Mixer", "Networking night for all tech organizations.", "Ana Santos", "Dec 18, 2026 4:00 PM", "Campus Quadrangle", 1, 300),
        (7, "Intro to Python Bootcamp", "Beginner-friendly Python crash course.", "Marco Rivera", "Oct 20, 2026 1:00 PM", "Computer Lab 3", 2, 100),
        (8, "Cybersecurity Awareness Talk", "Staying safe online: a talk for all students.", "Carlo Reyes", "Nov 10, 2026 2:00 PM", "AVR Room", 1, 150)
    ]

    cursor.executemany(
        'INSERT INTO events (id, title, description, speaker, start_time, venue, club_id, capacity) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        events_data
    )

    # 7. Randomize attendees for past and upcoming events
    student_user_ids = [u[0] for u in users_data if u[4] == 'student']
    attendance_rows = []

    for event_id in [1, 2, 3]:
        attendee_count = random.randint(1, min(80, len(student_user_ids)))
        chosen_students = random.sample(student_user_ids, attendee_count)
        base_time = datetime(2027, 1, 15, 13, 0, 0)
        for uid in chosen_students:
            scanned_at = base_time + timedelta(minutes=random.randint(1, 120))
            attendance_rows.append((event_id, uid, scanned_at.strftime('%Y-%m-%d %H:%M:%S')))

    for event_id, held_on, low, high in [(7, datetime(2026, 10, 20, 13, 0, 0), 55, 90),
                                         (8, datetime(2026, 11, 10, 14, 0, 0), 70, 120)]:
        for uid in random.sample(student_user_ids, random.randint(low, min(high, len(student_user_ids)))):
            scanned_at = held_on + timedelta(minutes=random.randint(1, 90))
            attendance_rows.append((event_id, uid, scanned_at.strftime('%Y-%m-%d %H:%M:%S')))

    cursor.executemany(
        'INSERT INTO attendance (event_id, user_id, scanned_at) VALUES (?, ?, ?)',
        attendance_rows
    )

    # 8. Starter activity feed
    now_utc = datetime.now(timezone.utc)
    starter_activity = [
        ('booking_approved',  'Booking approved — Robot Sprint',           1, 6, 2),
        ('booking_requested', 'Booking requested — Tech Summit Keynote',   1, 1, 5),
        ('event_created',     'Event created — Hackathon 2026',            1, 1, 20),
        ('event_created',     'Event created — Git & GitHub Workshop',     2, 3, 22),
        ('booking_approved',  'Booking approved — CPA Review Webinar',     1, 6, 30),
        ('member_joined',     'Ana Santos joined CSSG',                    1, 2, 52),
    ]
    cursor.executemany(
        'INSERT INTO activity_log (kind, message, club_id, actor_id, created_at) VALUES (?, ?, ?, ?, ?)',
        [(k, m, c, a, (now_utc - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')) for k, m, c, a, h in starter_activity]
    )

    conn.commit()
    conn.close()
    print("Database seeded successfully with 27 clubs, 8 dedicated members per club (216 members), venues, bookings, and events!")


if __name__ == '__main__':
    seed_data()
