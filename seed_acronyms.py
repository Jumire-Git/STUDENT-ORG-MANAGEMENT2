import sqlite3
db = 'c:/Users/wenskiie/Documents/Antigravity/STUDENT-ORG-MANAGEMENT2/backend/database.db'
conn = sqlite3.connect(db)
# Seed acronyms for existing clubs
conn.execute("UPDATE clubs SET acronym = 'CSSG' WHERE id = 1 AND (acronym IS NULL OR acronym = '')")
conn.execute("UPDATE clubs SET acronym = 'ITS' WHERE id = 2 AND (acronym IS NULL OR acronym = '')")
conn.commit()
# Verify
clubs = conn.execute("SELECT id, name, acronym FROM clubs").fetchall()
for c in clubs:
    print(f"Club {c[0]}: {c[1]} | acronym={c[2]}")
conn.close()
print("Done.")
