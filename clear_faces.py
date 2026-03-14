import sqlite3
import os

# Connect to the database
DATABASE_PATH = "safeguard.db"
if os.path.exists(DATABASE_PATH):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()
    
    print("Clearing old face encodings to migration to SFace engine...")
    cursor.execute("UPDATE workers SET face_encoding = NULL, face_image_path = NULL")
    
    conn.commit()
    conn.close()
    print("Database cleared. Ready for fresh analytical registration.")
else:
    print("Database not found. Skipping clear.")
