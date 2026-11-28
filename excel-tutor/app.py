"""Profe Excel: aprende Excel en español.   Run: streamlit run app.py"""
import uuid

import streamlit as st

from tutor import usage
from tutor.checker import Checker
from tutor.coach import Coach
from tutor.lessons import LESSONS

st.set_page_config(page_title="Profe Excel", page_icon="📗", layout="centered")

ss = st.session_state
ss.setdefault("session", uuid.uuid4().hex[:12])
ss.setdefault("attempts", {})      # lesson id -> submissions so far
ss.setdefault("results", {})       # lesson id -> last checker result
ss.setdefault("feedback", {})      # lesson id -> last tutor message
ss.setdefault("chats", {})         # lesson id -> [{"role", "content"}]
ss.setdefault("passed", set())


@st.cache_resource
def get_coach():
    return Coach()


coach = get_coach()

# ---------- sidebar ----------
st.sidebar.title("📗 Profe Excel")
st.sidebar.caption("Aprende Excel en español, paso a paso.")
labels = {lid: f"{'✅' if lid in ss.passed else '⬜'} {lid}. {L.title}" for lid, L in LESSONS.items()}
lid = st.sidebar.radio("Lecciones", list(LESSONS), format_func=labels.get)
st.sidebar.progress(len(ss.passed) / len(LESSONS), text=f"{len(ss.passed)} de {len(LESSONS)} lecciones")
if not coach.available():
    st.sidebar.info("El tutor con IA no está disponible ahora. El corrector sigue funcionando.")

L = LESSONS[lid]
attempts = ss.attempts.get(lid, 0)

# ---------- lesson ----------
st.title(f"Lección {L.id}: {L.title}")
st.markdown(L.intro)

st.subheader("1. Descarga tu práctica")
st.download_button("⬇️ Descargar archivo de práctica", L.workbook_bytes(), file_name=f"practica_leccion_{L.id}.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
st.caption("Ábrelo en Excel, llena las celdas amarillas con fórmulas y guárdalo.")

st.subheader("2. Sube tu archivo")
up = st.file_uploader("Tu archivo (.xlsx)", type=["xlsx"], key=f"up_{lid}")
if up and st.button("Revisar mi archivo", type="primary"):
    attempts += 1
    ss.attempts[lid] = attempts
    result = Checker(L).check(up.getvalue())
    usage.log_submission(ss.session, lid, attempts, result)
    ss.results[lid] = result
    if result.passed:
        ss.passed.add(lid)
    with st.spinner("El Profe está revisando tu trabajo…"):
        ss.feedback[lid] = coach.feedback(L, result, attempts, ss.session)[0]

result = ss.results.get(lid)
if result:
    st.subheader("3. Resultado")
    if result.error:
        st.error(result.error)
    else:
        ok, total = result.score()
        (st.success if result.passed else st.warning)(f"{ok} de {total} celdas correctas · intento {attempts}")
        for t in result.tasks:
            with st.expander(f"{'✅' if t.ok else '❌'} {t.label}", expanded=not t.ok):
                for c in t.cells:
                    shown = c.formula or ("(vacía)" if c.value is None else c.value)
                    st.markdown(f"{'✅' if c.ok else '❌'} **{c.cell}** · `{shown}`"
                                + ("" if c.ok else f" — {' '.join(c.messages)}"))
    st.markdown("#### 💬 El Profe dice")
    st.markdown(ss.feedback.get(lid, ""))
    if result.passed and lid != list(LESSONS)[-1]:
        st.balloons()
        st.info("¡Lección completada! Elige la siguiente en el menú de la izquierda.")

# ---------- chat ----------
st.subheader("¿Tienes una duda?")
chat = ss.chats.setdefault(lid, [])
for m in chat:
    st.chat_message(m["role"]).markdown(m["content"])
q = st.chat_input("Pregúntale al Profe sobre esta lección")
if q:
    st.chat_message("user").markdown(q)
    with st.spinner("Pensando…"):
        answer, _ = coach.chat(L, q, chat, attempts, ss.session, ss.results.get(lid))
    st.chat_message("assistant").markdown(answer)
    chat += [{"role": "user", "content": q}, {"role": "assistant", "content": answer}]

st.divider()
st.caption("Tus archivos se revisan y no se guardan. Solo guardamos estadísticas anónimas para mejorar las lecciones.")
