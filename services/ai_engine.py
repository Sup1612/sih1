import os
import json
from dotenv import load_dotenv
from groq import Groq

# Load environment variables from .env
load_dotenv()

CLASSIFICATION_SYSTEM_PROMPT = """You are an AI assistant for a Civic Grievance Redressal system.
Analyze the user's civic grievance input and extract structured information into a JSON object.

Output MUST contain the following keys:
- "summary": A clear, concise English summary of the issue.
- "extracted_location": Street names, landmarks, pin codes, or locations mentioned. If none found, return "Not specified".
- "urgency": Categorize urgency into exactly one of: "Low", "Medium", "High", "Critical".
- "department": Categorize into exactly one of the following exact options:
    - "Roads & Infrastructure"
    - "Water Supply & Sewage"
    - "Electricity & Public Lighting"
    - "Waste Management & Sanitation"
    - "Public Health"

Return strictly a valid JSON object matching this schema.
"""

ALLOWED_DEPARTMENTS = [
    "Roads & Infrastructure",
    "Water Supply & Sewage",
    "Electricity & Public Lighting",
    "Waste Management & Sanitation",
    "Public Health"
]

ALLOWED_URGENCIES = ["Low", "Medium", "High", "Critical"]

def get_groq_client() -> Groq:
    """Initialize and return the Groq SDK client."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "your_groq_api_key_here" or api_key.startswith("gsk_your"):
        raise ValueError("GROQ_API_KEY environment variable is not configured with a valid API key.")
    return Groq(api_key=api_key)

def transcribe_and_translate_audio(audio_file_path: str) -> str:
    """
    Uses model whisper-large-v3-turbo to convert regional language audio
    (Hindi, Kannada, Tamil, etc.) into English text.
    
    Args:
        audio_file_path (str): Path to the regional language audio file.
        
    Returns:
        str: English translated transcription.
    """
    if not os.path.exists(audio_file_path):
        raise FileNotFoundError(f"Audio file does not exist: {audio_file_path}")
        
    client = get_groq_client()
    
    with open(audio_file_path, "rb") as file:
        transcription = client.audio.translations.create(
            file=(os.path.basename(audio_file_path), file.read()),
            model="whisper-large-v3-turbo",
            response_format="json"
        )
        
    return transcription.text

def classify_grievance(text: str) -> dict:
    """
    Uses model llama-3.1-8b-instant with JSON mode enabled to parse
    the transcribed grievance text into structured fields.
    
    Args:
        text (str): The grievance description text in English.
        
    Returns:
        dict: Parsed dictionary containing summary, extracted_location, urgency, and department.
    """
    if not text or not text.strip():
        raise ValueError("Input text cannot be empty.")
        
    client = get_groq_client()
    
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": CLASSIFICATION_SYSTEM_PROMPT},
            {"role": "user", "content": f"Grievance Text:\n{text}"}
        ],
        response_format={"type": "json_object"},
        temperature=0.1
    )
    
    content = response.choices[0].message.content
    parsed_json = json.loads(content)
    
    # Validation & Fallbacks
    if "summary" not in parsed_json or not parsed_json["summary"]:
        parsed_json["summary"] = text[:100] + "..." if len(text) > 100 else text
        
    if "extracted_location" not in parsed_json:
        parsed_json["extracted_location"] = "Not specified"
        
    if parsed_json.get("urgency") not in ALLOWED_URGENCIES:
        parsed_json["urgency"] = "Medium"
        
    if parsed_json.get("department") not in ALLOWED_DEPARTMENTS:
        # Fallback keyword matching if LLM selected slightly variant text
        dept = parsed_json.get("department", "")
        if "road" in dept.lower() or "pothole" in dept.lower():
            parsed_json["department"] = "Roads & Infrastructure"
        elif "water" in dept.lower() or "sewage" in dept.lower() or "drain" in dept.lower():
            parsed_json["department"] = "Water Supply & Sewage"
        elif "electric" in dept.lower() or "light" in dept.lower() or "power" in dept.lower():
            parsed_json["department"] = "Electricity & Public Lighting"
        elif "waste" in dept.lower() or "garbage" in dept.lower() or "sanitation" in dept.lower():
            parsed_json["department"] = "Waste Management & Sanitation"
        else:
            parsed_json["department"] = "Public Health"
            
    return parsed_json
