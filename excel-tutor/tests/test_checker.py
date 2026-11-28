"""Checker evals: correct answers pass; each common beginner mistake is caught
with the right issue code. Run: python3 tests/test_checker.py
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openpyxl import load_workbook

from tutor.checker import Checker, normalize_formula
from tutor.lessons import LESSONS


def student_file(lesson_id, overrides=None, skip_solution=False):
    """Lesson workbook filled with the answer key, then with `overrides` {cell: content}."""
    L = LESSONS[lesson_id]
    wb = load_workbook(io.BytesIO(L.workbook_bytes()))
    ws = wb[L.sheet]
    if not skip_solution:
        for t in L.tasks:
            for c in t.cells:
                ws[c] = t.solution_for(c)
    for c, v in (overrides or {}).items():
        ws[c] = v
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def codes(lesson_id, overrides=None, **kw):
    r = Checker(LESSONS[lesson_id]).check(student_file(lesson_id, overrides, **kw))
    return r, r.issue_codes


def test_answer_keys_pass():
    for lid in LESSONS:
        r, c = codes(lid)
        assert r.passed, (lid, c, [(x.cell, x.value, x.messages) for t in r.tasks for x in t.cells if not x.ok])


def test_blank_workbook_is_all_empty():
    r, c = codes("1", skip_solution=True)
    assert c == ["EMPTY"] and r.score() == (0, 3)


def test_lesson1_mistakes():
    assert "HARDCODED" in codes("1", {"B14": 127680})[1]
    assert "WRONG_RANGE" in codes("1", {"B14": "=SUM(B2:B12)"})[1]
    assert "WRONG_FUNCTION" in codes("1", {"B15": "=SUM(B2:B13)/12"})[1]
    assert codes("1", {"B14": "=SUMA(B2:B13)"})[0].passed is False  # not valid in a saved file


def test_lesson2_missing_dollar():
    # The classic: =B2*G1 dragged down becomes =B3*G2 (empty) -> zero tax
    over = {f"C{r}": f"=B{r}*G{r - 1}" for r in range(2, 8)}
    r, c = codes("2", over)
    assert "MISSING_ABSOLUTE" in c and "WRONG_VALUE" in c


def test_lesson3_off_by_one():
    over = {f"C{r}": f'=IF(B{r}>=40,"Sí","No")' for r in range(2, 10)}
    r, c = codes("3", over)
    bad = [x.cell for t in r.tasks for x in t.cells if not x.ok]
    assert c == ["WRONG_VALUE"] and bad == ["C4", "C8"]  # María and Rosa worked exactly 40


def test_lesson3_accepts_no_accent_and_max():
    over = {f"C{r}": f'=IF(B{r}>40,"Si","No")' for r in range(2, 10)}
    over.update({f"D{r}": f"=MAX(B{r}-40,0)" for r in range(2, 10)})
    assert codes("3", over)[0].passed


def test_lesson4_mistakes():
    no_false = {f"C{r}": f"=VLOOKUP(A{r},Catalogo!$A$2:$C$7,2)" for r in range(2, 8)}
    assert "APPROX_MATCH" in codes("4", no_false)[1]
    relative = {f"D{r}": f"=VLOOKUP(A{r},Catalogo!A{r}:C{r + 5},3,FALSE)" for r in range(2, 8)}
    assert "TABLE_NOT_ABSOLUTE" in codes("4", relative)[1]
    index_match = {f"D{r}": f"=INDEX(Catalogo!$C$2:$C$7,MATCH(A{r},Catalogo!$A$2:$A$7,0))" for r in range(2, 8)}
    assert codes("4", index_match)[0].passed


def test_normalize_spanish_and_semicolons():
    assert normalize_formula('=SI(B2>40;"Sí";"No")') == normalize_formula('=IF(B2>40,"Si","No")')
    assert normalize_formula("=BUSCARV(A2;Catalogo!$A$2:$C$7;2;FALSO)") == \
        normalize_formula("=VLOOKUP(A2,Catalogo!A2:C7,2,FALSE)")


def test_wrong_file():
    r = Checker(LESSONS["2"]).check(student_file("1"))
    assert r.error and not r.passed
    assert Checker(LESSONS["1"]).check(b"not an excel file").error


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("pass", name)
