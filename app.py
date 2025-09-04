import os
import google.generativeai as genai
from dotenv import load_dotenv
from base64 import urlsafe_b64encode
from email.mime.text import MIMEText
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
import json
from datetime import datetime, timedelta

# Load API keys
load_dotenv()

# Configure Gemini
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.events"
]

def get_google_creds():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return creds

def summarize_email(text):
    prompt = f"""
    You are a helpful school assistant for parents.
    Input: A school email in German.

    1. Translate into English.
    2. Summarize the important actions (what to bring, tests, trips).
    3. If a date/time is present, extract it in ISO format (YYYY-MM-DD HH:MM).
    4. Return TWO parts:
       A) JSON object with keys: summary, action_items, date (null if none).
       B) A personalized parent-friendly email starting with:
          "Dear Parents," 
          - Explain briefly what is happening
          - List preparation items as bullet points
          - Close politely with something like "Best regards".

    Email:
    {text}
    """
    model = genai.GenerativeModel("gemini-1.5-flash")
    response = model.generate_content(prompt)
    return response.text

def send_gmail(creds, to, subject, body):
    service = build("gmail", "v1", credentials=creds)
    message = MIMEText(body)
    message["to"] = to
    message["subject"] = subject
    raw_message = urlsafe_b64encode(message.as_bytes()).decode()
    message = {"raw": raw_message}
    sent = service.users().messages().send(userId="me", body=message).execute()
    print(f"✅ Email sent! ID: {sent['id']}")

def create_calendar_event(creds, summary, description, date_str):
    service = build("calendar", "v3", credentials=creds)
    start = datetime.strptime(date_str, "%Y-%m-%d %H:%M")
    end = start + timedelta(hours=1)
    event = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start.isoformat(), "timeZone": "Europe/Zurich"},
        "end": {"dateTime": end.isoformat(), "timeZone": "Europe/Zurich"},
    }
    created = service.events().insert(calendarId="primary", body=event).execute()
    print(f"📅 Calendar event created: {created.get('htmlLink')}")

if __name__ == "__main__":
    creds = get_google_creds()
    german_email = input("Paste German school email: ")
    ai_output = summarize_email(german_email)
    print("🤖 AI Output:", ai_output)

    try:
        data = json.loads(ai_output)
    except:
        print("⚠️ Could not parse AI output as JSON.")
        data = {"summary": ai_output, "action_items": "", "date": None}

    # Always send email
    send_gmail(creds, "youremail@gmail.com", "School Email Summary", data["summary"])

    # If date exists → create calendar event
    if data.get("date"):
        create_calendar_event(creds, "School Event", data["summary"], data["date"])
