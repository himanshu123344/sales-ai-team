import streamlit as st, pandas as pd, json
from dotenv import load_dotenv
load_dotenv()
import db
from agents.auditor import audit_site
from agents.personalizer import write_email
from agents.sender import send_approved, sent_today

db.init()
st.set_page_config(page_title="Sales AI Team", layout="wide")
st.title("Sales AI Team - demo")
tab1, tab2, tab3, tab4 = st.tabs(["1. Leads", "2. Audit + Draft", "3. Approve", "4. Send / Status"])

with tab1:
    st.write("CSV upload karo (columns: business, website, email, niche, city) ya neeche manually add karo.")
    f = st.file_uploader("Leads CSV", type="csv")
    if f:
        df = pd.read_csv(f).fillna("")
        with db.conn() as c:
            for _, r in df.iterrows():
                c.execute("INSERT OR IGNORE INTO leads(business,website,email,niche,city) VALUES(?,?,?,?,?)",
                          (r.get("business",""), r.get("website",""), r.get("email",""), r.get("niche",""), r.get("city","")))
        st.success(f"{len(df)} leads import hui")
    with st.form("add"):
        c1, c2, c3, c4, c5 = st.columns(5)
        b, w, e, n, ct = c1.text_input("Business"), c2.text_input("Website"), c3.text_input("Email"), c4.text_input("Niche"), c5.text_input("City")
        if st.form_submit_button("Add lead") and w:
            with db.conn() as c:
                c.execute("INSERT OR IGNORE INTO leads(business,website,email,niche,city) VALUES(?,?,?,?,?)", (b, w, e, n, ct))
            st.rerun()

with tab2:
    with db.conn() as c:
        new = c.execute("SELECT * FROM leads WHERE status='new'").fetchall()
    st.write(f"{len(new)} leads audit ke liye ready")
    if st.button("Audit + Draft chalao (sab new leads)") and new:
        bar = st.progress(0)
        for i, l in enumerate(new):
            a = audit_site(l["website"])
            try:
                d = write_email(dict(l), a)
                with db.conn() as c:
                    c.execute("UPDATE leads SET audit=?, subject=?, body=?, status='drafted' WHERE id=?",
                              (json.dumps(a), d["subject"], d["body"], l["id"]))
            except Exception as ex:
                st.error(f"{l['business']}: {ex}")
            bar.progress((i + 1) / len(new))
        st.success("Done, Approve tab dekho")

with tab3:
    with db.conn() as c:
        drafts = c.execute("SELECT * FROM leads WHERE status='drafted'").fetchall()
    for l in drafts:
        with st.expander(f"{l['business']} - {l['website']}"):
            subj = st.text_input("Subject", l["subject"], key=f"s{l['id']}")
            body = st.text_area("Body", l["body"], height=220, key=f"b{l['id']}")
            email = st.text_input("Email", l["email"], key=f"e{l['id']}")
            c1, c2 = st.columns(2)
            if c1.button("Approve", key=f"a{l['id']}"):
                with db.conn() as c:
                    c.execute("UPDATE leads SET subject=?, body=?, email=?, status='approved' WHERE id=?", (subj, body, email, l["id"]))
                st.rerun()
            if c2.button("Skip", key=f"k{l['id']}"):
                with db.conn() as c:
                    c.execute("UPDATE leads SET status='skipped' WHERE id=?", (l["id"],))
                st.rerun()

with tab4:
    st.write(f"Aaj bheje gaye: {sent_today()}")
    if st.button("Approved emails bhejo"):
        log = st.empty(); msgs = []
        send_approved(lambda m: (msgs.append(m), log.write("\n\n".join(msgs))))
    with db.conn() as c:
        st.dataframe(pd.DataFrame([dict(r) for r in c.execute("SELECT business,website,email,status,sent_at FROM leads")]))
