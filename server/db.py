import os
import uuid
import random
from datetime import datetime, timezone
from typing import Dict, List, Optional
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")

# Initial seed departments
DEFAULT_DEPARTMENTS = [
    {"id": "d0000000-0000-0000-0000-000000000001", "name": "Roads & Infrastructure", "officer_email": "roads.officer@civic.gov.in"},
    {"id": "d0000000-0000-0000-0000-000000000002", "name": "Water Supply & Sewage", "officer_email": "water.officer@civic.gov.in"},
    {"id": "d0000000-0000-0000-0000-000000000003", "name": "Electricity & Public Lighting", "officer_email": "power.officer@civic.gov.in"},
    {"id": "d0000000-0000-0000-0000-000000000004", "name": "Waste Management & Sanitation", "officer_email": "sanitation.officer@civic.gov.in"},
    {"id": "d0000000-0000-0000-0000-000000000005", "name": "Public Health", "officer_email": "health.officer@civic.gov.in"}
]

# Check if valid Supabase client can be created
use_supabase = bool(
    SUPABASE_URL 
    and not SUPABASE_URL.startswith("https://your-project") 
    and SUPABASE_KEY 
    and not SUPABASE_KEY.startswith("your_supabase")
)

supabase_client = None
if use_supabase:
    try:
        from supabase import create_client
        supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
        print("[INFO] Connected to Supabase cloud instance.")
    except Exception as e:
        print(f"[WARN] Supabase connection failed: {e}. Falling back to in-memory database store.")
        use_supabase = False
else:
    print("[INFO] No live Supabase credentials set. Using in-memory high-fidelity database store for local testing.")

# High-fidelity in-memory database fallback store
class InMemoryDatabase:
    def __init__(self):
        self.users: List[Dict] = [
            {
                "id": "u0000000-0000-0000-0000-000000000001",
                "phone_number": "+919876543210",
                "preferred_language": "en",
                "created_at": datetime.now(timezone.utc).isoformat()
            }
        ]
        self.departments: List[Dict] = DEFAULT_DEPARTMENTS.copy()
        self.complaints: List[Dict] = []
        self.status_logs: List[Dict] = []

    def get_or_create_user(self, phone_number: str, preferred_language: str = "en") -> Dict:
        user = next((u for u in self.users if u["phone_number"] == phone_number), None)
        if not user:
            user = {
                "id": str(uuid.uuid4()),
                "phone_number": phone_number,
                "preferred_language": preferred_language,
                "created_at": datetime.now(timezone.utc).isoformat()
            }
            self.users.append(user)
        return user

    def get_department_by_name(self, dept_name: str) -> Dict:
        dept = next((d for d in self.departments if d["name"].lower() == dept_name.lower()), None)
        if not dept:
            # Match partial keywords
            for d in self.departments:
                if any(w in dept_name.lower() for w in d["name"].lower().split()):
                    return d
            dept = self.departments[0]
        return dept

    def get_department_by_id(self, dept_id: str) -> Optional[Dict]:
        return next((d for d in self.departments if d["id"] == dept_id), None)

    def generate_tracking_id(self) -> str:
        while True:
            rand_num = random.randint(1000, 9999)
            tracking_id = f"#GR-2026-{rand_num}"
            if not any(c["tracking_id"] == tracking_id for c in self.complaints):
                return tracking_id

    def create_complaint(self, data: Dict) -> Dict:
        now_str = datetime.now(timezone.utc).isoformat()
        complaint_id = str(uuid.uuid4())
        complaint = {
            "id": complaint_id,
            "tracking_id": data["tracking_id"],
            "citizen_phone": data["citizen_phone"],
            "raw_text": data["raw_text"],
            "translated_text": data.get("translated_text", data["raw_text"]),
            "department_id": data["department_id"],
            "urgency": data.get("urgency", "MEDIUM").upper(),
            "status": "PENDING",
            "lat": data.get("lat"),
            "long": data.get("long"),
            "photo_url": data.get("photo_url"),
            "created_at": now_str,
            "updated_at": now_str
        }
        self.complaints.append(complaint)

        # Trigger automatic status log
        log_entry = {
            "id": str(uuid.uuid4()),
            "complaint_id": complaint_id,
            "old_status": None,
            "new_status": "PENDING",
            "notes": "Complaint registered via SIH AI Gateway",
            "updated_at": now_str
        }
        self.status_logs.append(log_entry)
        return complaint

    def get_complaints(self, department: Optional[str] = None, urgency: Optional[str] = None, status: Optional[str] = None) -> List[Dict]:
        results = self.complaints.copy()
        if department:
            # Check if department is ID or Name
            dept_obj = self.get_department_by_id(department)
            dept_id = dept_obj["id"] if dept_obj else department
            results = [c for c in results if c.get("department_id") == dept_id or c.get("department_id") == department]
        if urgency:
            results = [c for c in results if c.get("urgency", "").upper() == urgency.upper()]
        if status:
            results = [c for c in results if c.get("status", "").upper() == status.upper()]
        return results

    def update_complaint_status(self, complaint_id_or_tracking: str, new_status: str, notes: Optional[str] = None) -> Optional[Dict]:
        complaint = next((c for c in self.complaints if c["id"] == complaint_id_or_tracking or c["tracking_id"] == complaint_id_or_tracking), None)
        if not complaint:
            return None
        
        old_status = complaint["status"]
        complaint["status"] = new_status.upper()
        now_str = datetime.now(timezone.utc).isoformat()
        complaint["updated_at"] = now_str
        
        log_entry = {
            "id": str(uuid.uuid4()),
            "complaint_id": complaint["id"],
            "old_status": old_status,
            "new_status": new_status.upper(),
            "notes": notes or f"Status updated to {new_status.upper()}",
            "updated_at": now_str
        }
        self.status_logs.append(log_entry)
        return complaint

    def get_complaint_with_timeline(self, tracking_id: str) -> Optional[Dict]:
        # Normalize tracking_id (#GR-2026-XXXX vs GR-2026-XXXX)
        clean_id = tracking_id if tracking_id.startswith("#") else f"#{tracking_id}"
        complaint = next((c for c in self.complaints if c["tracking_id"] == clean_id or c["tracking_id"] == tracking_id or c["id"] == tracking_id), None)
        if not complaint:
            return None
            
        dept = self.get_department_by_id(complaint.get("department_id", ""))
        complaint_copy = complaint.copy()
        complaint_copy["department_name"] = dept["name"] if dept else "General"
        
        logs = [l for l in self.status_logs if l["complaint_id"] == complaint["id"]]
        logs.sort(key=lambda x: x["updated_at"])
        
        return {
            "complaint": complaint_copy,
            "status_timeline": logs
        }

db_store = InMemoryDatabase()
