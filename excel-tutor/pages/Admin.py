"""Admin: usage, learning and cost monitoring. Protected by ADMIN_PASSWORD."""
import os

import streamlit as st

from tutor import usage
from tutor.checker import MESSAGES
from tutor.lessons import LESSONS

st.set_page_config(page_title="Profe Excel · Admin", page_icon="📊", layout="wide")
st.title("📊 Admin")

pw = os.environ.get("ADMIN_PASSWORD")
if not pw:
    st.warning("Set the ADMIN_PASSWORD environment variable to use this page.")
    st.stop()
if st.text_input("Password", type="password") != pw:
    st.stop()

subs = usage.query("SELECT * FROM submissions")
calls = usage.query("SELECT * FROM ai_calls")
if subs.empty and calls.empty:
    st.info("No activity yet.")
    st.stop()

# ---------- headline ----------
sessions = set(subs.session) | set(calls.session)
total_cost = calls.cost_usd.sum() if not calls.empty else 0.0
c = st.columns(5)
c[0].metric("Students (sessions)", len(sessions))
c[1].metric("Files checked", len(subs))
c[2].metric("AI cost today", f"${usage.spent_today():.2f}", help=f"Daily cap ${usage.DAILY_BUDGET:.2f}")
c[3].metric("AI cost total", f"${total_cost:.2f}")
c[4].metric("Cost per student", f"${total_cost / max(len(sessions), 1):.3f}")

# ---------- learning ----------
st.subheader("Lessons")
if not subs.empty:
    rows = []
    for lid, L in LESSONS.items():
        s = subs[subs.lesson == lid]
        if s.empty:
            continue
        passers = s[s.passed == 1].groupby("session").attempt.min()
        rows.append({"Lesson": f"{lid}. {L.title}", "Students tried": s.session.nunique(),
                     "Students passed": len(passers),
                     "Pass rate": f"{len(passers) / s.session.nunique():.0%}",
                     "Avg attempts to pass": round(passers.mean(), 1) if len(passers) else None})
    st.dataframe(rows, width="stretch", hide_index=True)

    st.subheader("Most common mistakes")
    issues = subs.issues.dropna().str.split(",").explode()
    issues = issues[issues != ""].value_counts()
    st.dataframe([{"Issue": k, "Times": v, "What the student sees": MESSAGES[k].split("(")[0].strip()}
                  for k, v in issues.items()], width="stretch", hide_index=True)

# ---------- reliability & cost ----------
st.subheader("AI reliability and cost")
if not calls.empty:
    real = calls[calls.fallback.isna()]
    c = st.columns(4)
    c[0].metric("AI replies", len(real))
    c[1].metric("Fallbacks (no key / budget / error)", int(calls.fallback.notna().sum()))
    c[2].metric("Answer leaks blocked", int(calls.leak_blocked.sum()))
    c[3].metric("Avg cost per reply", f"${real.cost_usd.mean():.4f}" if len(real) else "—")
    daily = calls.assign(day=calls.ts.str[:10]).groupby("day").cost_usd.sum()
    st.bar_chart(daily, y_label="USD")
    fb = calls.fallback.dropna().value_counts()
    if len(fb):
        st.caption("Fallback reasons: " + ", ".join(f"{k} ({v})" for k, v in fb.items()))
