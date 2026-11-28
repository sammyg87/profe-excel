"""The AI tutor ("Profe Excel"). It explains the checker's findings in plain
Spanish and answers questions. It never decides right or wrong: the checker does.

Safety nets, so it's reliable and cheap to run:
  * Answer-leak guardrail: before the 3rd attempt the model is never given the
    answer key, and any reply that still contains a solution formula is replaced.
  * Daily budget cap: past DAILY_BUDGET_USD, students get the checker's own
    Spanish feedback instead of AI replies.
  * No API key or an API error: same fallback. The app never breaks.
"""
from __future__ import annotations

import os
import re

from .checker import Result, normalize_formula
from .lessons import Lesson
from . import usage

MODEL = os.environ.get("TUTOR_MODEL", "claude-haiku-5-5")
REVEAL_AFTER = 3      # the answer may be shown from this attempt on
MAX_TOKENS = 500

SYSTEM = """Eres "Profe Excel", un tutor paciente que enseña Excel a principiantes que hablan español
(en Estados Unidos y Latinoamérica). Muchos nunca han usado una fórmula.

Cómo hablas:
- Español sencillo y neutro, de "tú". Frases cortas. Nada de jerga sin explicarla.
- Usa los nombres de funciones en español (SUMA, PROMEDIO, SI, BUSCARV) y menciona el nombre en
  inglés una vez si ayuda.
- Máximo 120 palabras. Usa viñetas cuando haya más de un error.
- Celebra lo que hicieron bien antes de corregir.

Cómo enseñas:
- Da PISTAS, no respuestas: señala la celda, qué parte de la fórmula revisar y por qué.
  No escribas la fórmula completa de la solución a menos que el mensaje diga que ya puedes.
- El resultado del corrector es la verdad. No digas que algo está bien si el corrector dice que no.
- Si te preguntan algo que no es de Excel, responde amablemente que solo ayudas con Excel."""


def _solution_patterns(lesson: Lesson, cells: set[str] | None = None) -> list[re.Pattern]:
    """Regexes matching each solution formula in normalized form, any row number."""
    pats = []
    for t in lesson.tasks:
        if cells is not None and not cells & set(t.cells):
            continue
        norm = normalize_formula(t.solution.replace("{r}", "999"))
        pats.append(re.compile(re.escape(norm).replace("999", r"\d+")))
    return pats


def leaks_answer(text: str, lesson: Lesson, cells: set[str] | None = None) -> bool:
    norm = normalize_formula(text)
    return any(p.search(norm) for p in _solution_patterns(lesson, cells))


def fallback_feedback(result: Result) -> str:
    """Code-only feedback in Spanish (no AI)."""
    if result.error:
        return result.error
    if result.passed:
        return "🎉 ¡Todo correcto! Tus fórmulas funcionan. Pasa a la siguiente lección."
    lines = []
    for t in result.tasks:
        for c in t.cells:
            if not c.ok:
                lines.append(f"- **{c.cell}**: {' '.join(c.messages)}")
    ok, total = result.score()
    return f"Vas bien: {ok} de {total} celdas correctas. Revisa estas:\n" + "\n".join(lines[:8])


class Coach:
    def __init__(self, model: str = MODEL):
        self.model = model
        self.client = None
        if os.environ.get("ANTHROPIC_API_KEY"):
            import anthropic
            self.client = anthropic.Anthropic()

    def available(self) -> bool:
        return self.client is not None and not usage.over_budget()

    def _ask(self, messages: list, session: str, lesson: Lesson, kind: str, cells: set | None,
             can_reveal: bool) -> str | None:
        """One model call with the leak guardrail. Returns None if the AI can't be used."""
        if not self.available():
            usage.log_call(session, lesson.id, kind, self.model,
                           fallback="no_key" if self.client is None else "budget")
            return None
        try:
            for attempt in range(2):
                resp = self.client.messages.create(model=self.model, max_tokens=MAX_TOKENS,
                                                   system=SYSTEM, messages=messages)
                text = "".join(b.text for b in resp.content if b.type == "text").strip()
                leaked = not can_reveal and leaks_answer(text, lesson, cells)
                usage.log_call(session, lesson.id, kind, self.model, resp.usage.input_tokens,
                               resp.usage.output_tokens, leak_blocked=leaked)
                if not leaked:
                    return text
                messages = messages + [{"role": "assistant", "content": text}, {"role": "user", "content":
                    "Esa respuesta incluye la fórmula de la solución. Todavía no se puede dar. "
                    "Reescríbela solo con pistas, sin la fórmula completa."}]
            return None  # still leaking after a retry: use code feedback
        except Exception as ex:  # network/API trouble: never break the app
            usage.log_call(session, lesson.id, kind, self.model, fallback=f"error:{type(ex).__name__}")
            return None

    def feedback(self, lesson: Lesson, result: Result, attempt: int, session: str) -> tuple[str, bool]:
        """Returns (text, used_ai)."""
        if result.error or result.passed:  # no AI needed (and no cost) for these
            return fallback_feedback(result), False
        failed = {c.cell for t in result.tasks for c in t.cells if not c.ok}
        can_reveal = attempt >= REVEAL_AFTER
        lines = [f"Lección: {lesson.title}. Intento número {attempt}.", "", "Resultado del corrector:"]
        for t, tdef in zip(result.tasks, lesson.tasks):
            for c in t.cells:
                status = "✓ correcto" if c.ok else "✗ " + " ".join(c.messages)
                lines.append(f"- {c.cell} ({t.label}): escribió {c.formula or repr(c.value)} → {status}")
                if not c.ok and can_reveal:
                    lines.append(f"  (solución, ya se puede mostrar: {tdef.solution_for(c.cell)})")
        lines.append("")
        lines.append("Ya puedes mostrar la fórmula de UNA celda como ejemplo." if can_reveal else
                     "Todavía NO des la fórmula de la solución: solo pistas.")
        lines.append("Explícale al estudiante qué corregir. Si el mismo error se repite en varias filas, dilo una vez.")
        text = self._ask([{"role": "user", "content": "\n".join(lines)}], session, lesson, "feedback",
                         failed, can_reveal)
        return (text, True) if text else (fallback_feedback(result), False)

    def chat(self, lesson: Lesson, question: str, history: list, attempt: int, session: str,
             last_result: Result | None = None) -> tuple[str, bool]:
        can_reveal = attempt >= REVEAL_AFTER
        context = (f"Contexto: el estudiante está en la lección «{lesson.title}». Explicación de la lección:\n"
                   f"{lesson.intro}\n\nIntentos hasta ahora: {attempt}. "
                   + ("Ya puedes mostrar fórmulas de la solución si las pide."
                      if can_reveal else "Todavía NO des fórmulas de la solución del ejercicio."))
        if last_result and not last_result.error:
            ok, total = last_result.score()
            context += f"\nÚltimo resultado: {ok} de {total} celdas correctas."
        msgs = [{"role": "user", "content": context}, {"role": "assistant", "content": "Entendido."}]
        msgs += history[-6:] + [{"role": "user", "content": question[:1000]}]
        text = self._ask(msgs, session, lesson, "chat", None, can_reveal)
        if text:
            return text, True
        return ("Ahora mismo no puedo responder preguntas. Revisa la explicación de la lección y "
                "sube tu archivo: el corrector te dirá qué celdas revisar."), False
