"""Tutor safety tests with a fake model (no API key needed). Run: python3 tests/test_coach.py"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["TUTOR_DB"] = tempfile.mktemp(suffix=".db")

from test_checker import student_file

from tutor import usage
from tutor.checker import Checker
from tutor.coach import Coach, leaks_answer
from tutor.lessons import LESSONS

L2, L4 = LESSONS["2"], LESSONS["4"]
wrong2 = Checker(L2).check(student_file("2", {f"C{r}": f"=B{r}*G{r - 1}" for r in range(2, 8)}))


def fake(*replies):
    queue = list(replies)
    def create(**kw):
        return NS(content=[NS(type="text", text=queue.pop(0))], usage=NS(input_tokens=800, output_tokens=150))
    return NS(messages=NS(create=create))


def coach_with(*replies):
    c = Coach()
    c.client = fake(*replies)
    return c


def test_leak_detection_any_language_or_row():
    assert leaks_answer("Escribe =B5*$G$1 en la celda", L2)
    assert leaks_answer("Prueba con `=b3 * g1`", L2)            # spaces, case, no $
    assert leaks_answer("=BUSCARV(A2;Catalogo!$A$2:$C$7;2;FALSO)", L4)  # Spanish + semicolons
    assert not leaks_answer("Revisa que G1 tenga signos de dólar ($).", L2)
    assert not leaks_answer("Usa la función BUSCARV con FALSO al final.", L4)


def test_hint_passes_through():
    text, ai = coach_with("¡Buen trabajo! En C3 revisa la referencia a G1: necesita $.").feedback(L2, wrong2, 1, "s1")
    assert ai and "G1" in text


def test_leak_is_rewritten_then_blocked():
    c = coach_with("La respuesta es =B2*$G$1", "Bien: pon =B2*$G$1 y arrastra")
    text, ai = c.feedback(L2, wrong2, 1, "s2")
    assert not ai and "C2" in text and not leaks_answer(text, L2)     # code fallback, no answer
    calls = usage.query("SELECT leak_blocked FROM ai_calls WHERE session='s2'")
    assert calls.leak_blocked.tolist() == [1, 1]


def test_reveal_allowed_on_third_attempt():
    text, ai = coach_with("Mira el ejemplo para C2: =B2*$G$1").feedback(L2, wrong2, 3, "s3")
    assert ai and "$G$1" in text


def test_no_key_falls_back():
    c = Coach()
    c.client = None
    text, ai = c.feedback(L2, wrong2, 1, "s4")
    assert not ai and "C2" in text


def test_budget_cap_falls_back():
    usage.DAILY_BUDGET, saved = 0.0, usage.DAILY_BUDGET
    try:
        text, ai = coach_with("no debería llamarse").feedback(L2, wrong2, 1, "s5")
        assert not ai
        assert usage.query("SELECT fallback FROM ai_calls WHERE session='s5'").fallback[0] == "budget"
    finally:
        usage.DAILY_BUDGET = saved


def test_api_error_falls_back():
    c = Coach()
    c.client = NS(messages=NS(create=lambda **kw: (_ for _ in ()).throw(ConnectionError("down"))))
    text, ai = c.feedback(L2, wrong2, 1, "s6")
    assert not ai and text


def test_costs_are_logged():
    coach_with("Pista: revisa G1.").chat(L2, "¿Qué hace el $?", [], 1, "s7")
    row = usage.query("SELECT * FROM ai_calls WHERE session='s7'").iloc[0]
    assert row.kind == "chat" and row.cost_usd == usage.cost(800, 150) > 0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("pass", name)
