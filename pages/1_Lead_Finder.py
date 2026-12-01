import streamlit as st, pandas as pd
from dotenv import load_dotenv
load_dotenv()
import db
from agents.lead_finder import run, NICHES

db.init()
st.title("Lead Finder (free)")
st.caption("OpenStreetMap se businesses + unki website se email. Result 100% complete nahi hota, jo bhi mile wo kaam ka hai.")

c1, c2, c3 = st.columns([2, 2, 1])
niche = c1.selectbox("Niche", list(NICHES.keys()) + ["(custom)"])
if niche == "(custom)":
    niche = c1.text_input("Custom niche word (jaise yoga)")
city = c2.text_input("City, Country", "Las Vegas, USA")
limit = c3.number_input("Max leads", 5, 100, 20)

if st.button("Leads dhoondo") and niche and city:
    log = st.empty(); msgs = []
    def progress(m):
        msgs.append(m); log.write("\n\n".join(msgs[-6:]))
    try:
        st.session_state["found"] = run(niche, city, int(limit), progress)
    except Exception as e:
        st.error(str(e))

found = st.session_state.get("found")
if found:
    df = pd.DataFrame(found)
    with_email = df[df["email"] != ""]
    st.success(f"{len(df)} leads mili, {len(with_email)} ke paas email hai")
    only_email = st.checkbox("Sirf email wali leads save karo", True)
    st.dataframe(df)
    if st.button("Database mein save karo"):
        rows = with_email if only_email else df
        with db.conn() as c:
            for _, r in rows.iterrows():
                c.execute("INSERT OR IGNORE INTO leads(business,website,email,niche,city) VALUES(?,?,?,?,?)",
                          (r["business"], r["website"], r["email"], r["niche"], r["city"]))
        st.success(f"{len(rows)} leads save ho gayi. Ab main page ke Audit + Draft tab par jao.")
