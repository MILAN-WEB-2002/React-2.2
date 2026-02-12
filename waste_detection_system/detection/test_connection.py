import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

print(f"URL: {SUPABASE_URL}")
# Do not print the key for security

if not SUPABASE_URL or not SUPABASE_KEY:
    print("Error: Missing SUPABASE_URL or SUPABASE_KEY in .env")
    exit(1)

try:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    response = supabase.table("incidents").select("*").limit(1).execute()
    print("Connection successful!")
    print(f"Rows found: {len(response.data)}")
    
    # Try inserting a dummy record
    data = {
        "vehicle_number": "TEST-123",
        "face_image_url": "https://via.placeholder.com/150",
        "vehicle_image_url": "https://via.placeholder.com/150",
        "full_image_url": "https://via.placeholder.com/150",
        "confidence": 0.99,
        "location": "Test Script"
    }
    supabase.table("incidents").insert(data).execute()
    print("Test insert successful! Check your dashboard.")
except Exception as e:
    print(f"Connection failed: {e}")
