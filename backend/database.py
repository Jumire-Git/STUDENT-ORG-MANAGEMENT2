import sqlite3
import os

DB_NAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.db")

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Users table with roles
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'officer', 'faculty', 'student')),
            student_id TEXT,
            year_level TEXT,
            course TEXT
        )
    ''')

    # 2. Clubs / Organizations table (Subsystem 1)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS clubs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            contact_email TEXT,
            acronym TEXT,
            category TEXT DEFAULT 'Technical',
            logo TEXT,
            status TEXT DEFAULT 'Active'
        )
    ''')

    # 3. Club Members table (Subsystem 1 - Linking users to clubs with approval status)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS club_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            club_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            role_in_club TEXT DEFAULT 'Member',
            status TEXT DEFAULT 'Approved' CHECK(status IN ('Pending', 'Approved', 'Rejected')),
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (club_id, user_id),
            FOREIGN KEY (club_id) REFERENCES clubs (id),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')

    # 4. Announcements table (Subsystem 1)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            club_id INTEGER,
            user_id INTEGER,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            visibility TEXT DEFAULT 'public' CHECK(visibility IN ('public', 'members_only')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (club_id) REFERENCES clubs (id),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')

    # 5. Venues & Equipment table (Subsystem 2)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS venues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('Room', 'Equipment', 'Space')),
            capacity INTEGER,
            approver_email TEXT
        )
    ''')

    # 6. Bookings table (Subsystem 2)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            venue_id INTEGER,
            user_id INTEGER,
            event_description TEXT,
            start_time TEXT,
            end_time TEXT,
            status TEXT DEFAULT 'Pending' CHECK(status IN ('Pending', 'Approved', 'Rejected')),
            FOREIGN KEY (venue_id) REFERENCES venues (id),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')

    # 7. Events table (Subsystem 3)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            speaker TEXT,
            start_time TEXT,
            venue TEXT,
            club_id INTEGER DEFAULT 1,
            capacity INTEGER DEFAULT 200,
            FOREIGN KEY (club_id) REFERENCES clubs (id)
        )
    ''')

    # 8. Attendance table (Subsystem 3)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER,
            user_id INTEGER,
            scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (event_id) REFERENCES events (id),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')

    # 9. Activity log: one row per notable action (feeds the dashboard's Recent Activity)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            message TEXT NOT NULL,
            club_id INTEGER,
            actor_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (club_id) REFERENCES clubs (id),
            FOREIGN KEY (actor_id) REFERENCES users (id)
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_activity_recent ON activity_log (created_at DESC, id DESC)')

    # Older database.db files: add any column the code now expects (no-op if it already exists)
    for table, col, col_type in [
        ('clubs', 'acronym', 'TEXT'),
        ('clubs', 'category', "TEXT DEFAULT 'Technical'"),
        ('clubs', 'logo', 'TEXT'),
        ('clubs', 'status', "TEXT DEFAULT 'Active'"),
        ('events', 'club_id', 'INTEGER DEFAULT 1'),
        ('events', 'capacity', 'INTEGER DEFAULT 200'),
    ]:
        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
        except sqlite3.OperationalError:
            pass

    # One club per person: a user may have only ONE active (Approved or Pending) membership.
    # Rejected requests don't count, so a rejected student can apply elsewhere.
    try:
        cursor.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_club
            ON club_members (user_id) WHERE status IN ('Pending', 'Approved')
        ''')
    except sqlite3.IntegrityError:
        print("WARNING: some users are already in more than one club, so the one-club rule "
              "could not be enforced in the database. Run seed.py on a fresh database.db, "
              "or remove the duplicate memberships.")

    conn.commit()
    conn.close()
    print("All Phase 0 database tables initialized successfully!")

if __name__ == '__main__':
    init_db()