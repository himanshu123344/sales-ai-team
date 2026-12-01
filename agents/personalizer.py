import os, json
from google import genai

COMMON = """Rules: under 120 words. Plain, friendly, human tone. Do NOT invent any fact, compliment, number or personal connection. No hype, no guarantees, no fake urgency. Return ONLY JSON: {"subject": "...", "body": "..."}"""

def _prompt(kind, who, lead, issues):
    biz = f"{lead['business']} ({lead['niche']}, {lead['city']})"
    if kind == "no_site":
        return f"""You are writing a short cold email from {who}, a freelance web developer who builds simple, mobile-friendly websites for local businesses.
Target: {biz}.
The ONLY fact you know: {issues[0]}.
Say you looked for their website and could not find one. You may add one generic line on why a simple website helps (customers check Google on their phone for services, hours and booking before visiting). Offer a free 10-minute call to show what a simple site for their business could look like.
{COMMON}"""
    if kind == "redesign":
        return f"""You are writing a short cold email from {who}, a freelance web developer (WordPress, Elementor, WooCommerce, SEO).
Target: {biz}, website {lead['website']}.
VERIFIED issues (the ONLY facts you may use): {json.dumps(issues)}
Their site looks outdated or has structural problems, so propose a modern redesign (mobile-first, fast, clear booking or contact button). Pick the 2-3 strongest issues, use exact numbers when present, and explain the business impact in one plain line each. Offer a free 10-minute walkthrough plus a short written redesign plan.
{COMMON}"""
    return f"""You are writing a short cold email from {who}, a freelance web developer (WordPress, Elementor, WooCommerce, SEO).
Target: {biz}, website {lead['website']}.
VERIFIED issues (the ONLY facts you may use): {json.dumps(issues)}
Their site is basically fine, so propose targeted fixes, not a rebuild. Pick the 2-3 issues that cost them the most customers, use exact numbers when present, explain impact in one plain line each. Offer a free 10-minute walkthrough or a short written report of fixes.
{COMMON}"""

def write_email(lead: dict, audit: dict, kind: str = "fix") -> dict:
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    name = os.getenv("SENDER_NAME", "")
    biz = os.getenv("SENDER_BUSINESS", "").strip()
    who = f"{name} of {biz}" if biz else name
    resp = client.models.generate_content(
        model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        contents=_prompt(kind, who, lead, audit["issues"][:5]),
        config={"response_mime_type": "application/json"},
    )
    d = json.loads(resp.text)
    sig = name + (f", {biz}" if biz else "")
    d["body"] += f"\n\n--\n{sig}\n{os.getenv('SENDER_ADDRESS', '')}\nNot interested? Reply 'unsubscribe' and I won't email again."
    return d
