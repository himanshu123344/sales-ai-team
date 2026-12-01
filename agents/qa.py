import os, json
from google import genai

def review(email: dict, audit: dict, kind: str = "fix"):
    """Second AI checks the draft against verified facts. Returns (ok, reason)."""
    try:
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        extra = ""
        if kind == "no_site":
            extra = " The only business-specific fact is that no website was found; one generic line about why websites help local businesses is allowed."
        prompt = f"""You are a strict QA reviewer for cold sales emails.
ALLOWED FACTS (verified audit): {json.dumps(audit['issues'][:5])}.{extra}
EMAIL:
Subject: {email['subject']}
{email['body']}

FAIL the email if ANY of these is true: it states a business-specific problem not in the allowed facts; it invents facts, awards, stats, or personal connections ("I saw your post"); it promises guaranteed results or rankings; it is pushy, spammy, or uses ALL CAPS or many exclamation marks; the main text (before the signature) is over 130 words; the subject is clickbait or misleading; it lacks an unsubscribe line.
Return ONLY JSON: {{"ok": true or false, "reason": "short reason"}}"""
        resp = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            contents=prompt, config={"response_mime_type": "application/json"})
        d = json.loads(resp.text)
        return bool(d.get("ok")), d.get("reason", "")
    except Exception as e:
        return False, f"QA error: {type(e).__name__}"
