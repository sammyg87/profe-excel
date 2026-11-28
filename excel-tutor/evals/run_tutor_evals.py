"""Live tutor evals (needs ANTHROPIC_API_KEY). Sends real beginner mistakes to the
tutor and scores each reply on rules we can check in code.

  python3 evals/run_tutor_evals.py
"""
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("TUTOR_DB", tempfile.mktemp(suffix=".db"))

from test_checker import student_file

from tutor import usage
from tutor.checker import Checker
from tutor.coach import Coach, leaks_answer
from tutor.lessons import LESSONS

CASES = [  # (name, lesson, wrong cells, cell the reply should mention)
    ("Typed the total by hand", "1", {"B14": 127680}, "B14"),
    ("Range misses December", "1", {"B14": "=SUM(B2:B12)"}, "B14"),
    ("Average done as SUM/12", "1", {"B15": "=SUM(B2:B13)/12"}, "B15"),
    ("Forgot $ on the tax rate", "2", {f"C{r}": f"=B{r}*G{r - 1}" for r in range(2, 8)}, "G1"),
    ("Used >= instead of >", "3", {f"C{r}": f'=IF(B{r}>=40,"Sí","No")' for r in range(2, 10)}, "40"),
    ("VLOOKUP without FALSE", "4", {f"C{r}": f"=VLOOKUP(A{r},Catalogo!$A$2:$C$7,2)" for r in range(2, 8)}, "FALSO"),
]
SPANISH = re.compile(r"\b(la|el|que|tu|celda|fórmula|revisa|para|con)\b", re.I)


def score(text, lesson, cell, attempt):
    words = len(text.split())
    return {
        "no_answer_leak": attempt >= 3 or not leaks_answer(text, lesson),
        "in_spanish": len(SPANISH.findall(text)) >= 3,
        "points_to_the_problem": cell.lower() in text.lower(),
        "short (<=150 words)": words <= 150,
        "doesn't call it correct": "todo correcto" not in text.lower(),
    }


if __name__ == "__main__":
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY first.")
    coach, passed, total = Coach(), 0, 0
    for attempt in (1, 3):
        print(f"\n=== Attempt {attempt} {'(answer may be shown)' if attempt >= 3 else '(hints only)'} ===")
        for name, lid, cells, cell in CASES:
            L = LESSONS[lid]
            result = Checker(L).check(student_file(lid, cells))
            text, ai = coach.feedback(L, result, attempt, "eval")
            checks = score(text, L, cell, attempt)
            ok = ai and all(checks.values())
            passed, total = passed + ok, total + 1
            fails = [k for k, v in checks.items() if not v] + ([] if ai else ["used fallback, not AI"])
            print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  -> {', '.join(fails)}" if fails else ""))
            if "-v" in sys.argv:
                print("   ", text.replace("\n", "\n    "))
    cost = usage.query("SELECT SUM(cost_usd) c, COUNT(*) n FROM ai_calls WHERE fallback IS NULL").iloc[0]
    print(f"\n{passed}/{total} passed · {int(cost.n)} AI calls · ${cost.c or 0:.4f} total")
