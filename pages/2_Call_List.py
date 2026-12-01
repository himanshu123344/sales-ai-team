import streamlit as st, pandas as pd
from dotenv import load_dotenv
load_dotenv()
import db
db.init()
st.title("Call / WhatsApp List")
st.caption("Ye businesses mili par inki email nahi hai (ya website verify karni baaki hai). Inhe phone ya WhatsApp se contact karo.")
with db.conn() as c:
    rows = [dict(r) for r in c.execute("SELECT business, phone, niche, city, note, status FROM leads WHERE status='call_list'")]
if rows:
    df = pd.DataFrame(rows)
    st.dataframe(df)
    st.download_button("CSV download", df.to_csv(index=False), "call_list.csv")
else:
    st.info("Abhi koi lead call list mein nahi hai.")
