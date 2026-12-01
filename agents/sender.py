import os, smtplib, time, random
from email.message import EmailMessage
from datetime import date
from db import conn

def sent_today() -> int:
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM leads WHERE date(sent_at)=?", (str(date.today()),)).fetchone()[0]

def send_approved(progress=lambda m: None, should_continue=lambda: True):
    limit = int(os.getenv("DAILY_SEND_LIMIT", 15))
    with conn() as c:
        leads = c.execute("SELECT * FROM leads WHERE status='approved' AND email!=''").fetchall()
    for l in leads:
        if not should_continue():
            progress("Send window ya STOP file: ruk gaya."); break
        if sent_today() >= limit:
            progress("Daily limit reached, baaki kal."); break
        msg = EmailMessage()
        msg["From"] = f"{os.getenv('SENDER_NAME')} <{os.getenv('SMTP_EMAIL')}>"
        msg["To"] = l["email"]; msg["Subject"] = l["subject"]
        msg.set_content(l["body"])
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
                s.login(os.getenv("SMTP_EMAIL"), os.getenv("SMTP_APP_PASSWORD"))
                s.send_message(msg)
            with conn() as c:
                c.execute("UPDATE leads SET status='sent', sent_at=datetime('now') WHERE id=?", (l["id"],))
            progress(f"Sent: {l['business']}")
        except Exception as e:
            progress(f"Failed {l['business']}: {e}")
        time.sleep(random.randint(180, 480))  # 3-8 min gap
