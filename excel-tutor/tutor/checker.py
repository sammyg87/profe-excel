"""Grades a student's workbook in code: no AI involved, so the verdict is reliable.

Values come from the cached results Excel saves in the file. If they're missing
(e.g. a file written by a script), pycel recalculates the formulas.
"""
from __future__ import annotations

import io
import logging
import re
import tempfile
import unicodedata
from dataclasses import dataclass, field

from openpyxl import load_workbook

from .lessons import ES_NAMES, Lesson

# Spanish-facing messages for each issue code
MESSAGES = {
    "EMPTY": "La celda está vacía.",
    "HARDCODED": "Escribiste el número a mano. Usa una fórmula (empieza con =).",
    "WRONG_FUNCTION": "La fórmula no usa la función que pide el ejercicio ({funcs}).",
    "WRONG_RANGE": "El rango no es el correcto. Revisa que incluya todas las filas de datos ({refs}).",
    "MISSING_ABSOLUTE": "La referencia a {ref} necesita el signo $ ({abs}) para no moverse al arrastrar.",
    "APPROX_MATCH": "Falta el último argumento FALSO en BUSCARV. Sin él, Excel puede traer un dato equivocado.",
    "TABLE_NOT_ABSOLUTE": "La tabla de búsqueda no tiene $ y se movió al arrastrar la fórmula.",
    "FORMULA_ERROR": "La fórmula da un error ({value}).",
    "WRONG_VALUE": "El resultado es {got} y debería ser {want}.",
}

logging.getLogger("pycel").setLevel(logging.CRITICAL)

FUNC_RE = re.compile(r"([A-Z][A-Z0-9\.]*)\s*\(")


@dataclass
class CellResult:
    cell: str
    ok: bool
    formula: str | None
    value: object
    issues: list[str] = field(default_factory=list)       # issue codes
    messages: list[str] = field(default_factory=list)     # Spanish


@dataclass
class TaskResult:
    label: str
    cells: list[CellResult]

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.cells)


@dataclass
class Result:
    lesson_id: str
    tasks: list[TaskResult]
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and all(t.ok for t in self.tasks)

    @property
    def issue_codes(self) -> list[str]:
        return sorted({i for t in self.tasks for c in t.cells for i in c.issues})

    def score(self) -> tuple[int, int]:
        cells = [c for t in self.tasks for c in t.cells]
        return sum(c.ok for c in cells), len(cells)


def normalize_formula(f: str) -> str:
    """Comparable form: English names, commas, no spaces/$/_xlfn, upper case, no accents."""
    s = unicodedata.normalize("NFKD", str(f)).encode("ascii", "ignore").decode().upper()
    s = s.replace("_XLFN.", "").replace("_XLWS.", "").replace(" ", "").replace("$", "").replace(";", ",")
    for en, es in ES_NAMES.items():
        s = re.sub(rf"\b{es}\(", f"{en}(", s)
    s = re.sub(r"\bFALSO\b", "FALSE", s)
    s = re.sub(r"\bVERDADERO\b", "TRUE", s)
    return s.lstrip("=")


def _norm_text(v) -> str:
    return unicodedata.normalize("NFKD", str(v)).encode("ascii", "ignore").decode().strip().lower()


def _same(got, want) -> bool:
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        try:
            return abs(float(got) - float(want)) <= max(0.005, abs(float(want)) * 1e-6)
        except (TypeError, ValueError):
            return False
    return _norm_text(got) == _norm_text(want)


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    return f'"{v}"' if isinstance(v, str) else str(v)


def _vlookup_args(formula: str) -> list[str] | None:
    m = re.search(r"VLOOKUP\((.*)\)", formula)
    if not m:
        return None
    depth, cur, args = 0, "", []
    for ch in m.group(1):
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        if ch == "," and depth == 0:
            args.append(cur)
            cur = ""
        else:
            cur += ch
    args.append(cur)
    return args


class Checker:
    def __init__(self, lesson: Lesson):
        self.lesson = lesson

    def check(self, file_bytes: bytes) -> Result:
        L = self.lesson
        try:
            wb_f = load_workbook(io.BytesIO(file_bytes), data_only=False)
            wb_v = load_workbook(io.BytesIO(file_bytes), data_only=True)
        except Exception:
            return Result(L.id, [], "No pude abrir el archivo. Asegúrate de subir un archivo de Excel (.xlsx).")
        if L.sheet not in wb_f.sheetnames:
            return Result(L.id, [], f"No encontré la hoja «{L.sheet}». ¿Subiste el archivo de esta lección?")
        ws_f, ws_v = wb_f[L.sheet], wb_v[L.sheet]
        evaluator = None

        def value_of(cell: str, raw):
            nonlocal evaluator
            cached = ws_v[cell].value
            if cached is not None or not isinstance(raw, str) or not raw.startswith("="):
                return cached
            if evaluator is None:  # no cached results: recalculate
                from pycel import ExcelCompiler
                tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
                tmp.write(file_bytes)
                tmp.close()
                evaluator = ExcelCompiler(filename=tmp.name)
            try:
                return evaluator.evaluate(f"{L.sheet}!{cell}")
            except Exception:
                return None

        tasks = []
        for t in L.tasks:
            cells = []
            for cell, want in zip(t.cells, t.expected):
                raw = ws_f[cell].value
                formula = raw if isinstance(raw, str) and raw.startswith("=") else None
                got = value_of(cell, raw)
                cr = CellResult(cell, True, formula, got)
                norm = normalize_formula(formula) if formula else ""
                for chk in t.checks:
                    code, ctx = self._run(chk, cell, raw, formula, norm, got, want, t)
                    if code:
                        cr.issues.append(code)
                        cr.messages.append(MESSAGES[code].format(**ctx))
                        if code in ("EMPTY", "HARDCODED"):
                            break
                cr.ok = not cr.issues
                cells.append(cr)
            tasks.append(TaskResult(t.label, cells))
        return Result(L.id, tasks)

    @staticmethod
    def _run(chk, cell, raw, formula, norm, got, want, task):
        typ = chk["type"]
        if typ == "formula":
            if raw is None or str(raw).strip() == "":
                return "EMPTY", {}
            if not formula:
                return "HARDCODED", {}
        elif typ == "uses":
            used = set(FUNC_RE.findall(norm))
            if not used & set(chk["funcs"]):
                names = " o ".join(ES_NAMES.get(f, f) for f in chk["funcs"])
                return "WRONG_FUNCTION", {"funcs": names}
        elif typ == "range":
            if not any(r in norm for r in chk["refs"]):
                return "WRONG_RANGE", {"refs": ", ".join(chk["refs"])}
        elif typ == "absolute":
            ref = chk["ref"]
            col, row = re.match(r"([A-Z]+)(\d+)", ref).groups()
            if f"${col}${row}" not in formula.upper().replace(" ", ""):
                return "MISSING_ABSOLUTE", {"ref": ref, "abs": f"${col}${row}"}
        elif typ == "exact_match":
            args = _vlookup_args(norm)
            if args is not None:
                if len(args) < 4 or args[3] not in ("FALSE", "0"):
                    return "APPROX_MATCH", {}
                if "$" not in formula and "VLOOKUP" in norm and not _same(got, want):
                    return "TABLE_NOT_ABSOLUTE", {}
        elif typ == "value":
            if isinstance(got, str) and got.startswith("#"):
                return "FORMULA_ERROR", {"value": got}
            if got is None or not _same(got, want):
                return "WRONG_VALUE", {"got": _fmt(got) if got is not None else "vacío", "want": _fmt(want)}
        return None, {}
