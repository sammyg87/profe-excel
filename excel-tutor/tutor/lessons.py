"""Lessons: Spanish explanations, practice workbooks, and the answer key.

Formulas in an .xlsx file are always stored in English (SUM, IF, VLOOKUP),
whatever language the student's Excel shows (SUMA, SI, BUSCARV). So the
answer key and checks are in English; everything the student reads is Spanish.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill

YELLOW = PatternFill("solid", fgColor="FFF2CC")
BOLD = Font(bold=True)

# English name in the file -> Spanish name in Excel
ES_NAMES = {"SUM": "SUMA", "AVERAGE": "PROMEDIO", "MAX": "MAX", "MIN": "MIN", "IF": "SI",
            "VLOOKUP": "BUSCARV", "XLOOKUP": "BUSCARX", "INDEX": "INDICE", "MATCH": "COINCIDIR"}


@dataclass
class Task:
    """One thing to fill in: one cell, or the same formula down several rows."""
    cells: list[str]
    label: str                  # Spanish, shown to the student
    solution: str               # English formula with {r} for the row, e.g. "=B{r}*$E$1"
    expected: list              # expected value per cell
    checks: list[dict] = field(default_factory=list)

    def solution_for(self, cell: str) -> str:
        return self.solution.format(r="".join(ch for ch in cell if ch.isdigit()))


@dataclass
class Lesson:
    id: str
    title: str
    sheet: str
    intro: str                  # Spanish markdown
    tasks: list[Task]
    build: callable             # (Workbook) -> None, writes the exercise data

    def workbook_bytes(self) -> bytes:
        wb = Workbook()
        wb.remove(wb.active)
        self.build(wb)
        ws = wb[self.sheet]
        for t in self.tasks:
            for c in t.cells:
                ws[c].fill = YELLOW
            ws[t.cells[0]].comment = Comment(t.label, "Tutor")
        ins = wb.create_sheet("Instrucciones", 0)
        ins["A1"], ins["A1"].font = f"Lección: {self.title}", Font(bold=True, size=14)
        ins["A3"] = f"Trabaja en la hoja «{self.sheet}». Llena las celdas amarillas con fórmulas (no escribas los números a mano)."
        for i, t in enumerate(self.tasks, start=5):
            rng = t.cells[0] if len(t.cells) == 1 else f"{t.cells[0]}:{t.cells[-1]}"
            ins[f"A{i}"] = f"• {rng}: {t.label}"
        ins[f"A{len(self.tasks) + 6}"] = "Cuando termines, guarda el archivo y súbelo a la página del tutor."
        ins.column_dimensions["A"].width = 110
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()


def _header(ws, labels):
    for i, h in enumerate(labels, start=1):
        c = ws.cell(row=1, column=i, value=h)
        c.font = BOLD


# ---------------- Lesson 1: SUMA, PROMEDIO, MAX ----------------
MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Septiembre", "Octubre", "Noviembre", "Diciembre"]
VENTAS = [8450, 7920, 9310, 10200, 11050, 12400, 13100, 12850, 10900, 10100, 9600, 11800]


def _build1(wb):
    ws = wb.create_sheet("Ventas")
    _header(ws, ["Mes", "Ventas ($)"])
    for i, (m, v) in enumerate(zip(MESES, VENTAS), start=2):
        ws[f"A{i}"], ws[f"B{i}"] = m, v
    ws["A14"], ws["A15"], ws["A16"] = "Total del año", "Promedio mensual", "Mejor mes ($)"
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 14


L1 = Lesson(
    id="1", title="SUMA, PROMEDIO y MAX", sheet="Ventas", build=_build1,
    intro="""
### ¿Qué vas a aprender?
Cómo sumar, sacar el promedio y encontrar el número más alto de una lista **con fórmulas**, para que Excel haga las cuentas por ti.

### La idea clave
Toda fórmula empieza con **=**. Después va el nombre de la función y, entre paréntesis, el **rango** de celdas. Por ejemplo, para unas calificaciones en C2 a C8:

| Quieres… | Fórmula | En Excel en inglés |
|---|---|---|
| Sumar | `=SUMA(C2:C8)` | `SUM` |
| Promedio | `=PROMEDIO(C2:C8)` | `AVERAGE` |
| El más alto | `=MAX(C2:C8)` | `MAX` |

`C2:C8` quiere decir "de la celda C2 hasta la C8".

> 💡 **¿Por qué no escribir el número a mano?** Si cambia una venta, la fórmula se actualiza sola. Un número escrito a mano, no.

> Si tu Excel usa **punto y coma** (`;`) en lugar de coma, úsalo. Funciona igual.

### Tu práctica
Una taquería anotó sus ventas de cada mes. Calcula el total del año, el promedio mensual y el mejor mes.
""",
    tasks=[
        Task(["B14"], "Total de ventas del año", "=SUM(B2:B13)", [sum(VENTAS)],
             [{"type": "formula"}, {"type": "uses", "funcs": ["SUM"]}, {"type": "range", "refs": ["B2:B13"]}, {"type": "value"}]),
        Task(["B15"], "Promedio de ventas por mes", "=AVERAGE(B2:B13)", [sum(VENTAS) / 12],
             [{"type": "formula"}, {"type": "uses", "funcs": ["AVERAGE"]}, {"type": "range", "refs": ["B2:B13"]}, {"type": "value"}]),
        Task(["B16"], "Ventas del mejor mes", "=MAX(B2:B13)", [max(VENTAS)],
             [{"type": "formula"}, {"type": "uses", "funcs": ["MAX"]}, {"type": "range", "refs": ["B2:B13"]}, {"type": "value"}]),
    ],
)

# ---------------- Lesson 2: referencias absolutas ----------------
PRODUCTOS = [("Café de olla", 3.25), ("Pan dulce", 1.75), ("Champurrado", 3.50),
             ("Tamal de puerco", 2.95), ("Horchata grande", 4.00), ("Elote preparado", 5.50)]
TASA = 0.0825
ROWS2 = list(range(2, 2 + len(PRODUCTOS)))


def _build2(wb):
    ws = wb.create_sheet("Precios")
    _header(ws, ["Producto", "Precio ($)", "Impuesto ($)", "Total ($)"])
    for r, (p, v) in zip(ROWS2, PRODUCTOS):
        ws[f"A{r}"], ws[f"B{r}"] = p, v
    ws["F1"], ws["G1"] = "Tasa de impuesto", TASA
    ws["F1"].font = BOLD
    ws["G1"].number_format = "0.00%"
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["F"].width = 18


L2 = Lesson(
    id="2", title="Referencias absolutas ($)", sheet="Precios", build=_build2,
    intro="""
### ¿Qué vas a aprender?
Cómo usar **una sola celda** (como la tasa de impuesto) en muchas fórmulas, sin que se "mueva" cuando arrastras la fórmula hacia abajo.

### El problema
Si en C2 escribes `=B2*G1` y arrastras hacia abajo, Excel cambia **todas** las referencias: en C3 queda `=B3*G2`, pero G2 está vacía. ¡El impuesto sale en cero!

### La solución: el signo $
El `$` "congela" la referencia:

| Escribes | Al arrastrar hacia abajo |
|---|---|
| `G1` | cambia a G2, G3… ❌ |
| `$G$1` | se queda en G1 ✅ |

Atajo: escribe `G1` y presiona **F4** (en Mac: **Cmd + T**). Excel le pone los `$` solo.

### Tu práctica
Una panadería tiene la tasa de impuesto en **G1**.
1. En **C2**, calcula el impuesto: precio × tasa. Usa `$G$1`. Luego arrastra hasta C7.
2. En **D2**, calcula el total: precio + impuesto. Arrastra hasta D7.
""",
    tasks=[
        Task([f"C{r}" for r in ROWS2], "Impuesto = Precio × Tasa (usa $G$1 y arrastra)", "=B{r}*$G$1",
             [round(v * TASA, 6) for _, v in PRODUCTOS],
             [{"type": "formula"}, {"type": "absolute", "ref": "G1"}, {"type": "value"}]),
        Task([f"D{r}" for r in ROWS2], "Total = Precio + Impuesto", "=B{r}+C{r}",
             [round(v * (1 + TASA), 6) for _, v in PRODUCTOS],
             [{"type": "formula"}, {"type": "value"}]),
    ],
)

# ---------------- Lesson 3: SI ----------------
EMPLEADOS = [("Ana", 38), ("Luis", 45), ("María", 40), ("José", 52), ("Carmen", 36),
             ("Pedro", 41), ("Rosa", 40), ("Miguel", 48)]
ROWS3 = list(range(2, 2 + len(EMPLEADOS)))


def _build3(wb):
    ws = wb.create_sheet("Horas")
    _header(ws, ["Empleado", "Horas en la semana", "¿Horas extra?", "Horas extra"])
    for r, (n, h) in zip(ROWS3, EMPLEADOS):
        ws[f"A{r}"], ws[f"B{r}"] = n, h
    for col, w in zip("ABCD", (14, 20, 16, 14)):
        ws.column_dimensions[col].width = w


L3 = Lesson(
    id="3", title="La función SI", sheet="Horas", build=_build3,
    intro="""
### ¿Qué vas a aprender?
Cómo hacer que Excel **tome una decisión**: "si pasa esto, pon una cosa; si no, pon otra".

### La estructura
`=SI(prueba, valor_si_verdadero, valor_si_falso)`

Ejemplo: `=SI(C2>=70, "Aprobado", "Reprobado")` se lee: *si C2 es mayor o igual que 70, escribe "Aprobado"; si no, escribe "Reprobado".*

| Símbolo | Significa |
|---|---|
| `>` | mayor que |
| `>=` | mayor o igual que |
| `<` | menor que |
| `=` | igual a |

> ⚠️ El texto va **entre comillas** ("Sí"). Los números van sin comillas.
> En inglés la función se llama `IF`.

### Tu práctica
Las horas extra se pagan **después de 40 horas** (40 exactas no cuentan).
1. En **C2:C9**: ¿tiene horas extra? Escribe "Sí" o "No".
2. En **D2:D9**: ¿cuántas horas extra? Si pasó de 40, la diferencia; si no, 0.
""",
    tasks=[
        Task([f"C{r}" for r in ROWS3], '¿Horas extra? "Sí" si trabajó más de 40 horas, si no "No"',
             '=IF(B{r}>40,"Sí","No")', ["Sí" if h > 40 else "No" for _, h in EMPLEADOS],
             [{"type": "formula"}, {"type": "uses", "funcs": ["IF"]}, {"type": "value"}]),
        Task([f"D{r}" for r in ROWS3], "Horas extra: horas − 40 si pasó de 40, si no 0",
             "=IF(B{r}>40,B{r}-40,0)", [max(h - 40, 0) for _, h in EMPLEADOS],
             [{"type": "formula"}, {"type": "uses", "funcs": ["IF", "MAX"]}, {"type": "value"}]),
    ],
)

# ---------------- Lesson 4: BUSCARV ----------------
CATALOGO = [("P101", "Tortillas (paquete)", 3.50), ("P102", "Frijoles (lata)", 1.89),
            ("P103", "Arroz (2 lb)", 2.49), ("P104", "Salsa verde", 4.25),
            ("P105", "Queso fresco", 5.99), ("P106", "Crema", 3.79)]
PEDIDO = [("P103", 4), ("P101", 10), ("P106", 2), ("P104", 3), ("P102", 6), ("P105", 1)]
CAT = {c: (n, p) for c, n, p in CATALOGO}
ROWS4 = list(range(2, 2 + len(PEDIDO)))
LOOKUPS = ["VLOOKUP", "XLOOKUP", "INDEX"]


def _build4(wb):
    ws = wb.create_sheet("Pedido")
    _header(ws, ["Código", "Cantidad", "Producto", "Precio ($)", "Total ($)"])
    for r, (c, q) in zip(ROWS4, PEDIDO):
        ws[f"A{r}"], ws[f"B{r}"] = c, q
    ws.column_dimensions["C"].width = 22
    cat = wb.create_sheet("Catalogo")
    _header(cat, ["Código", "Producto", "Precio ($)"])
    for i, row in enumerate(CATALOGO, start=2):
        for j, v in enumerate(row, start=1):
            cat.cell(row=i, column=j, value=v)
    cat.column_dimensions["B"].width = 22


L4 = Lesson(
    id="4", title="BUSCARV: buscar datos en otra tabla", sheet="Pedido", build=_build4,
    intro="""
### ¿Qué vas a aprender?
Cómo traer datos de otra tabla usando un código, en vez de copiarlos a mano.

### La estructura
`=BUSCARV(qué_busco, dónde_busco, número_de_columna, FALSO)`

Ejemplo, con una lista de clientes: `=BUSCARV(F2, Clientes!$A$2:$D$50, 3, FALSO)`
- **F2**: el número de cliente que busco.
- **Clientes!$A$2:$D$50**: la tabla donde busco. Lleva `$` para que no se mueva al arrastrar.
- **3**: quiero la 3.ª columna de esa tabla (por ejemplo, el teléfono).
- **FALSO**: quiero la coincidencia **exacta**.

> ⚠️ **Nunca olvides el FALSO.** Sin él, Excel busca un valor "parecido" y puede traer el producto equivocado sin avisarte.
> En inglés: `VLOOKUP(..., FALSE)`. Si tienes Excel 365, también puedes usar `BUSCARX` (`XLOOKUP`).

### Tu práctica
Llegó un pedido con códigos de producto. La hoja **Catalogo** tiene nombre y precio de cada código.
1. **C2:C7**: el nombre del producto (columna 2 del catálogo).
2. **D2:D7**: el precio (columna 3 del catálogo).
3. **E2:E7**: el total = cantidad × precio.
""",
    tasks=[
        Task([f"C{r}" for r in ROWS4], "Producto: BUSCARV del código, columna 2, FALSO",
             "=VLOOKUP(A{r},Catalogo!$A$2:$C$7,2,FALSE)", [CAT[c][0] for c, _ in PEDIDO],
             [{"type": "formula"}, {"type": "uses", "funcs": LOOKUPS}, {"type": "exact_match"}, {"type": "value"}]),
        Task([f"D{r}" for r in ROWS4], "Precio: BUSCARV del código, columna 3, FALSO",
             "=VLOOKUP(A{r},Catalogo!$A$2:$C$7,3,FALSE)", [CAT[c][1] for c, _ in PEDIDO],
             [{"type": "formula"}, {"type": "uses", "funcs": LOOKUPS}, {"type": "exact_match"}, {"type": "value"}]),
        Task([f"E{r}" for r in ROWS4], "Total = Cantidad × Precio", "=B{r}*D{r}",
             [round(q * CAT[c][1], 6) for c, q in PEDIDO],
             [{"type": "formula"}, {"type": "value"}]),
    ],
)

LESSONS = {l.id: l for l in (L1, L2, L3, L4)}
