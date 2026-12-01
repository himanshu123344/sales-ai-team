"""Run: python autopilot.py   (stop: create a file named STOP in this folder, or Ctrl+C)"""
import os, re, time, json, random
from datetime import datetime
from dotenv import load_dotenv
load_dotenv()
import db
from agents.lead_finder import run as find_leads, find_no_website, has_website
from agents.filters import good_lead, clean_website, EMAIL_OK
from agents.auditor import audit_site, classify
from agents.personalizer import write_email
from agents.qa import review
from agents.sender import send_approved

db.init()
TARGETS = [t.split("|") for t in os.getenv("AUTOPILOT_TARGETS", "med spa|Henderson, Nevada, USA;salon|Las Vegas, USA").split(";") if "|" in t]
MIN_ISSUES = int(os.getenv("MIN_ISSUES", 3))
AUTO_APPROVE = os.getenv("AUTO_APPROVE", "true").lower() == "true"
INCLUDE_NO_SITE = os.getenv("INCLUDE_NO_WEBSITE", "true").lower() == "true"
NOSITE_AUTO = os.getenv("NOSITE_AUTO_APPROVE", "false").lower() == "true"
SEND_START, SEND_END = int(os.getenv("SEND_START_HOUR", 19)), int(os.getenv("SEND_END_HOUR", 23))
BATCH = int(os.getenv("BATCH_PER_CYCLE", 8))
CYCLE_MIN = int(os.getenv("CYCLE_MINUTES", 60))
LIMIT = int(os.getenv("DAILY_SEND_LIMIT", 15))

def log(m):
    line = f"[{datetime.now():%Y-%m-%d %H:%M}] {m}"
    print(line, flush=True)
    os.makedirs("data", exist_ok=True)
    with open("data/autopilot.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")

def stopped():
    return os.path.exists("STOP")

def in_window():
    return SEND_START <= datetime.now().hour < SEND_END

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def count(status):
    with db.conn() as c:
        return c.execute("SELECT COUNT(*) FROM leads WHERE status IN (%s)" % ",".join("?" * len(status)), status).fetchone()[0]

def find_more():
    if count(["new", "approved", "drafted"]) >= LIMIT * 2 or not TARGETS:
        return
    niche, city = [x.strip() for x in random.choice(TARGETS)]
    log(f"Leads dhoondh raha hoon: {niche} / {city}")
    # 1) businesses WITH a website (fix or redesign pitch)
    try:
        found = find_leads(niche, city, 40)
    except Exception as e:
        log(f"Lead finder error: {e}"); found = []
    added = 0
    for l in found:
        l["website"] = clean_website(l["website"])
        ok, why = good_lead(l)
        if not ok:
            continue
        with db.conn() as c:
            added += c.execute("INSERT OR IGNORE INTO leads(business,website,email,niche,city) VALUES(?,?,?,?,?)",
                               (l["business"], l["website"], l["email"], l["niche"], l["city"])).rowcount
    log(f"{added} website wali leads add hui")
    # 2) businesses WITHOUT a website (new website pitch)
    if not INCLUDE_NO_SITE:
        return
    try:
        nosite = find_no_website(niche, city, 25)
    except Exception as e:
        log(f"No-website finder error: {e}"); return
    new_email = call = 0
    for l in nosite:
        if stopped(): return
        has = has_website(l["business"], city)
        time.sleep(2)
        if has is True:
            continue  # they do have a site, OpenStreetMap just lacked it
        verified = has is False
        emailed = verified and EMAIL_OK.match(l["email"] or "")
        status = "new" if emailed else "call_list"
        note = "" if verified else "website verify nahi ho paayi, pehle Google par check karo"
        with db.conn() as c:
            n = c.execute("INSERT OR IGNORE INTO leads(business,website,email,niche,city,status,kind,phone,note) VALUES(?,?,?,?,?,?,?,?,?)",
                          (l["business"], f"none:{slug(l['business'])}-{slug(city)}", l["email"], niche, city,
                           status, "no_site", l["phone"], note)).rowcount
        if n:
            new_email += status == "new"; call += status == "call_list"
    log(f"No-website leads: {new_email} email ke liye, {call} call list mein")

def process_new():
    with db.conn() as c:
        new = c.execute("SELECT * FROM leads WHERE status='new' LIMIT ?", (BATCH,)).fetchall()
    for l in new:
        if stopped(): return
        if l["kind"] == "no_site":
            a = {"ok": True, "issues": ["No website is listed for this business in public directories"],
                 "count": 1, "health": 0, "flags": []}
            kind = "no_site"
        else:
            a = audit_site(l["website"])
            if not a["ok"] or len(a["issues"]) < MIN_ISSUES:
                with db.conn() as c:
                    c.execute("UPDATE leads SET status='rejected', note=?, audit=? WHERE id=?",
                              ("site theek hai ya open nahi hui", json.dumps(a), l["id"]))
                log(f"Skip {l['business']}: sirf {len(a['issues'])} issues"); continue
            kind = classify(a)
        try:
            d = write_email(dict(l), a, kind)
        except Exception as e:
            log(f"Draft error {l['business']}: {e}"); continue
        ok, why = review(d, a, kind)
        auto = AUTO_APPROVE and (kind != "no_site" or NOSITE_AUTO)
        status = "approved" if (ok and auto) else "drafted"
        note = "auto-approved" if status == "approved" else (f"manual review: {why}" if not ok else "manual review (no-website lead)")
        with db.conn() as c:
            c.execute("UPDATE leads SET audit=?, subject=?, body=?, status=?, note=?, health=?, kind=? WHERE id=?",
                      (json.dumps(a), d["subject"], d["body"], status, note, a["health"], kind, l["id"]))
        log(f"{l['business']} [{kind}]: health {a['health']}/100 -> {status}")

def cycle():
    find_more()
    process_new()
    if not (os.getenv("SMTP_EMAIL") and os.getenv("SMTP_APP_PASSWORD")):
        log("SMTP_EMAIL / SMTP_APP_PASSWORD .env mein nahi hai, sending skip"); return
    if in_window():
        send_approved(log, should_continue=lambda: in_window() and not stopped())
    else:
        log(f"Send window ({SEND_START}:00-{SEND_END}:00) abhi nahi hai, approved leads wait kar rahi hain")

if __name__ == "__main__":
    log(f"Autopilot start | auto_approve={AUTO_APPROVE} | no_site={INCLUDE_NO_SITE} | daily_limit={LIMIT} | targets={TARGETS}")
    while not stopped():
        try:
            cycle()
        except Exception as e:
            log(f"Cycle error: {e}")
        for _ in range(CYCLE_MIN * 2):
            if stopped(): break
            time.sleep(30)
    log("STOP file mili, autopilot band.")
