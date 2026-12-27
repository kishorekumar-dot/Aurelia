import sqlite3
import os

db_path = "academic_review.db"
if not os.path.exists(db_path):
    print("academic_review.db does not exist")
    exit(0)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()
tables = [row[0] for row in cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
print("Tables in academic_review.db:", tables)

for t in ["submissions", "findings", "policies", "reviews", "documents"]:
    if t in tables:
        cols = cursor.execute(f"PRAGMA table_info({t})").fetchall()
        print(f"\n=== {t} columns ===")
        for c in cols:
            print(c)
        idxs = cursor.execute(f"PRAGMA index_list({t})").fetchall()
        print(f"=== {t} indexes ===")
        for i in idxs:
            print(i)
            idx_info = cursor.execute(f"PRAGMA index_info({i[1]})").fetchall()
            print(f"   info: {idx_info}")
