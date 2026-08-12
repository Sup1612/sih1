import os
import sys
import tempfile
import random
from typing import Optional
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Ensure root directory is on Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.ai_engine import classify_grievance, transcribe_and_translate_audio
from server.db import db_store, supabase_client, use_supabase
from server.schemas import (
    CreateComplaintSchema,
    UpdateStatusSchema,
    ComplaintResponseSchema,
    TrackComplaintResponseSchema
)

app = FastAPI(
    title="SIH Civic Grievance REST API Gateway",
    description="Backend service linking Supabase Database and Groq AI Engine for grievance ingestion, AI classification, routing, and tracking.",
    version="1.0.0"
)

# Enable CORS for web frontend dashboard access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Citizen Portal static app directory
citizen_portal_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "apps", "citizen-portal")
if os.path.exists(citizen_portal_dir):
    app.mount("/citizen", StaticFiles(directory=citizen_portal_dir, html=True), name="citizen")

# Mount Officer Dashboard static app directory
officer_dashboard_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "apps", "officer-dashboard")
if os.path.exists(officer_dashboard_dir):
    app.mount("/dashboard", StaticFiles(directory=officer_dashboard_dir, html=True), name="dashboard")

VALID_STATUSES = ["PENDING", "IN_PROGRESS", "RESOLVED", "REJECTED"]

@app.get("/")
def read_root():
    return {
        "status": "online",
        "service": "SIH Civic Grievance Backend Gateway",
        "database": "Supabase Cloud" if use_supabase else "In-Memory Store"
    }

@app.post("/api/complaints", response_model=ComplaintResponseSchema, status_code=status.HTTP_201_CREATED)
async def create_complaint(
    text: Optional[str] = Form(None),
    citizen_phone: str = Form("+919876543210"),
    lat: Optional[float] = Form(None),
    long: Optional[float] = Form(None),
    photo_url: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None)
):
    """
    Accepts text or audio input + optional lat/long coordinates and photo URL.
    Passes text/audio through Groq AI engine.
    Maps department string to department_id.
    Generates tracking ID #GR-2026-XXXX and inserts into database with status 'PENDING'.
    """
    raw_text = text or ""
    
    # 1. Handle Audio Processing if file uploaded
    if audio:
        suffix = os.path.splitext(audio.filename or "audio.mp3")[1]
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_file:
            content = await audio.read()
            tmp_file.write(content)
            tmp_path = tmp_file.name
            
        try:
            raw_text = transcribe_and_translate_audio(tmp_path)
        except Exception as e:
            # Fallback if audio transcription fails or no API key set
            if not raw_text:
                raw_text = "Audio grievance submission (Transcription unavailable)"
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
                
    if not raw_text or not raw_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'text' or an 'audio' file must be provided."
        )

    # 2. Process text through AI classification engine
    try:
        ai_res = classify_grievance(raw_text)
    except Exception as e:
        # Graceful fallback for offline test environments
        ai_res = {
            "summary": raw_text[:100],
            "extracted_location": "Landmark from text",
            "urgency": "MEDIUM",
            "department": "Roads & Infrastructure"
        }

    dept_name = ai_res.get("department", "Roads & Infrastructure")
    urgency_val = ai_res.get("urgency", "MEDIUM").upper()
    summary_text = ai_res.get("summary", raw_text)
    
    # 3. Database Operations
    if use_supabase and supabase_client:
        try:
            # Upsert User
            supabase_client.table("users").upsert({"phone_number": citizen_phone}).execute()
            
            # Find Department ID
            dept_resp = supabase_client.table("departments").select("id").eq("name", dept_name).execute()
            if dept_resp.data:
                dept_id = dept_resp.data[0]["id"]
            else:
                # Fallback to first department
                all_depts = supabase_client.table("departments").select("id").execute()
                dept_id = all_depts.data[0]["id"] if all_depts.data else None
                
            # Generate Unique Tracking ID #GR-2026-XXXX
            rand_code = random.randint(1000, 9999)
            tracking_id = f"#GR-2026-{rand_code}"
            
            complaint_payload = {
                "tracking_id": tracking_id,
                "citizen_phone": citizen_phone,
                "raw_text": raw_text,
                "translated_text": summary_text,
                "department_id": dept_id,
                "urgency": urgency_val,
                "status": "PENDING",
                "lat": lat,
                "long": long,
                "photo_url": photo_url
            }
            
            inserted = supabase_client.table("complaints").insert(complaint_payload).execute()
            created_record = inserted.data[0]
            return created_record
        except Exception as err:
            print(f"[WARN] Supabase write failed ({err}). Switching to database store fallback.")
            
    # Fallback / In-Memory Store Execution
    db_store.get_or_create_user(citizen_phone)
    dept_obj = db_store.get_department_by_name(dept_name)
    tracking_id = db_store.generate_tracking_id()
    
    created_record = db_store.create_complaint({
        "tracking_id": tracking_id,
        "citizen_phone": citizen_phone,
        "raw_text": raw_text,
        "translated_text": summary_text,
        "department_id": dept_obj["id"],
        "urgency": urgency_val,
        "lat": lat,
        "long": long,
        "photo_url": photo_url
    })
    
    return created_record

@app.get("/api/complaints", response_model=list)
def get_complaints(
    department: Optional[str] = Query(None, description="Department ID or department name filter"),
    urgency: Optional[str] = Query(None, description="Urgency level filter: LOW, MEDIUM, HIGH, CRITICAL"),
    status: Optional[str] = Query(None, description="Status filter: PENDING, IN_PROGRESS, RESOLVED, REJECTED")
):
    """
    Returns filtered list of grievances for officer dashboard.
    """
    if use_supabase and supabase_client:
        try:
            query = supabase_client.table("complaints").select("*, departments(name)")
            if department:
                query = query.eq("department_id", department)
            if urgency:
                query = query.eq("urgency", urgency.upper())
            if status:
                query = query.eq("status", status.upper())
            res = query.execute()
            return res.data
        except Exception as e:
            print(f"[WARN] Supabase query error ({e}). Using store fallback.")
            
    return db_store.get_complaints(department=department, urgency=urgency, status=status)

@app.patch("/api/complaints/{id}/status", response_model=dict)
def update_complaint_status(id: str, payload: UpdateStatusSchema):
    """
    Updates complaint status ('PENDING', 'IN_PROGRESS', 'RESOLVED', 'REJECTED')
    and creates a status audit log.
    """
    new_status = payload.status.upper()
    if new_status not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status '{payload.status}'. Must be one of: {VALID_STATUSES}"
        )
        
    if use_supabase and supabase_client:
        try:
            updated = supabase_client.table("complaints").update({
                "status": new_status,
                "updated_at": "now()"
            }).eq("id", id).execute()
            
            if updated.data:
                # Add notes to status log if provided
                if payload.notes:
                    supabase_client.table("status_logs").insert({
                        "complaint_id": id,
                        "new_status": new_status,
                        "notes": payload.notes
                    }).execute()
                return updated.data[0]
        except Exception as e:
            print(f"[WARN] Supabase update failed ({e}). Using store fallback.")

    updated_record = db_store.update_complaint_status(id, new_status, notes=payload.notes)
    if not updated_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Complaint with ID or tracking code '{id}' not found."
        )
    return updated_record

@app.get("/api/complaints/track/{tracking_id}", response_model=TrackComplaintResponseSchema)
def track_complaint(tracking_id: str):
    """
    Fetches complaint details and complete status timeline for citizen tracking.
    """
    # Clean URL encoding or missing prefix
    clean_tracking_id = tracking_id if tracking_id.startswith("#") else f"#{tracking_id}"
    
    if use_supabase and supabase_client:
        try:
            complaint_res = supabase_client.table("complaints").select("*, departments(name)").or_(
                f"tracking_id.eq.{tracking_id},tracking_id.eq.{clean_tracking_id}"
            ).execute()
            
            if complaint_res.data:
                comp = complaint_res.data[0]
                logs_res = supabase_client.table("status_logs").select("*").eq("complaint_id", comp["id"]).order("updated_at").execute()
                return {
                    "complaint": comp,
                    "status_timeline": logs_res.data or []
                }
        except Exception as e:
            print(f"[WARN] Supabase tracking fetch failed ({e}). Using store fallback.")
            
    res = db_store.get_complaint_with_timeline(clean_tracking_id)
    if not res:
        # Try raw tracking_id
        res = db_store.get_complaint_with_timeline(tracking_id)
        
    if not res:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No grievance found with tracking ID '{tracking_id}'."
        )
        
    return res
