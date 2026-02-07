import pandas as pd
import mysql.connector

# 1. Load CSV
try:
    df = pd.read_csv('user_info.csv', dtype=str) # Read ALL as strings to be safe
except FileNotFoundError:
    print("Error: File not found.")
    exit()

# Clean data (remove NaN)
df = df.where(pd.notnull(df), None)

# 2. Connect
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="sandeep123", # <--- UPDATE PASSWORD
    database="naac_db"
)
cursor = conn.cursor()

print(f"Loaded {len(df)} rows. Starting update...")
matched_count = 0

# 3. Update Loop
sql = """
    UPDATE users 
    SET department = %s, designation = %s, mobile = %s, full_name = %s
    WHERE user_id = %s
"""

for index, row in df.iterrows():
    # CLEANING DATA: Strip spaces and ensure string format
    u_id = str(row['userid']).strip()
    
    dept = row['dept']
    if dept: dept = str(dept).strip()
    
    desig = row['desig']
    if desig: desig = str(desig).strip()
    
    mob = row['mobile']
    if mob: mob = str(mob).strip()
    
    f_name = row['fname']
    if f_name: f_name = str(f_name).strip()

    # Execute Update
    values = (dept, desig, mob, f_name, u_id)
    cursor.execute(sql, values)
    
    # Check if a row was actually touched
    if cursor.rowcount > 0:
        matched_count += 1

# 4. Commit and Verify
conn.commit()
print(f"--------------------------------------------------")
print(f"Script Finished. Total users updated in DB: {matched_count}")
print(f"--------------------------------------------------")

# 5. Verification Check (Let's check one user to be sure)
# We take the first ID from the CSV and check the DB
test_id = str(df.iloc[0]['userid']).strip()
cursor.execute("SELECT user_id, full_name, department FROM users WHERE user_id = %s", (test_id,))
result = cursor.fetchone()

if result:
    print(f"VERIFICATION for User ID {test_id}:")
    print(f"   Name in DB: {result[1]}")
    print(f"   Dept in DB: {result[2]}")
else:
    print(f"WARNING: Could not find User ID {test_id} in the database to verify.")

cursor.close()
conn.close()