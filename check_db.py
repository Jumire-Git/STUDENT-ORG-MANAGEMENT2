import sqlite3
db = 'c:/Users/wenskiie/Documents/Antigravity/STUDENT-ORG-MANAGEMENT2/backend/database.db'
conn = sqlite3.connect(db)
conn.row_factory = sqlite3.Row
cols = [r[1] for r in conn.execute("PRAGMA table_info(club_members)").fetchall()]
print("club_members columns:", cols)
rows = conn.execute("SELECT u.name, cm.role_in_club FROM club_members cm JOIN users u ON cm.user_id=u.id WHERE cm.club_id=1").fetchall()
print("Club 1 members:")
for r in rows:
    print(dict(r))
rows2 = conn.execute("SELECT u.name, cm.role_in_club FROM club_members cm JOIN users u ON cm.user_id=u.id WHERE cm.club_id=2").fetchall()
print("Club 2 members:")
for r in rows2:
    print(dict(r))
# Check clubs
clubs = conn.execute("SELECT id, name, acronym FROM clubs").fetchall()
print("Clubs:", [dict(c) for c in clubs])
conn.close()
