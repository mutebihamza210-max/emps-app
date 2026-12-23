import app as app_module
from werkzeug.security import generate_password_hash

app_module.init_db()
conn = app_module.get_db()

print("Using database:", app_module.DB_NAME)

# 1. Ensure Admin account (admin / admin123)
admin_row = conn.execute(
    "SELECT id FROM staff_users WHERE username = ?", ("admin",)
).fetchone()
if admin_row:
    conn.execute(
        "UPDATE staff_users SET password_hash = ?, full_name = ?, role = 'admin' WHERE id = ?",
        (generate_password_hash("admin123"), "School Admin", admin_row["id"]),
    )
    print("Updated admin password -> admin / admin123")
else:
    conn.execute(
        "INSERT INTO staff_users (username, password_hash, full_name, role) VALUES (?, ?, ?, 'admin')",
        ("admin", generate_password_hash("admin123"), "School Admin"),
    )
    print("Created admin -> admin / admin123")

# 2. Ensure Demo Pupils (EMPS/2026/001 & 002 / pupil123)
demo_pupils = [
    ("EMPS/2026/001", "Amina Nakato", "P.4 Blue", "Mr. Nakato", "0700123456", "pupil123", 800000),
    ("EMPS/2026/002", "Brian Ssemwanga", "P.5 Green", "Mrs. Ssemwanga", "0770987654", "pupil123", 900000),
]

for code, name, cls, pname, pphone, pw, fees in demo_pupils:
    row = conn.execute(
        "SELECT id FROM pupils WHERE UPPER(pupil_code) = ?", (code.upper(),)
    ).fetchone()
    pw_hash = generate_password_hash(pw)
    if row:
        conn.execute(
            """UPDATE pupils
               SET full_name=?, class_name=?, parent_name=?, parent_phone=?, password_hash=?, total_fees=?
               WHERE id=?""",
            (name, cls, pname, pphone, pw_hash, fees, row["id"]),
        )
        print(f"Updated pupil {code} -> {pw}")
    else:
        conn.execute(
            """INSERT INTO pupils
               (pupil_code, full_name, class_name, parent_name, parent_phone, password_hash, total_fees)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (code, name, cls, pname, pphone, pw_hash, fees),
        )
        print(f"Created pupil {code} -> {pw}")

conn.commit()

print("\nPupils in database:")
for r in conn.execute("SELECT pupil_code, full_name, class_name FROM pupils").fetchall():
    print(" -", r["pupil_code"], "|", r["full_name"], "|", r["class_name"])

print("\nStaff in database:")
for r in conn.execute("SELECT username, full_name, role FROM staff_users").fetchall():
    print(" -", r["username"], "|", r["full_name"], "|", r["role"])

conn.close()