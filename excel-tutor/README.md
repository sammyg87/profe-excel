# Profe Excel: an AI Excel tutor in Spanish

A web app that teaches Excel to beginners **in Spanish**. Students read a short lesson, download a practice workbook, do it in Excel and upload it. **Code grades the workbook** and an **AI tutor** explains the mistakes in plain Spanish with hints, not answers.

Built as the first product for a Spanish-language Excel training business aimed at Spanish speakers in the U.S. and Latin America.

## Why it's built this way

| Problem with "just ask an AI" | What this app does |
|---|---|
| AI can say a wrong answer is right | A **deterministic checker** grades every cell. The AI only explains what the checker found. |
| AI gives away the answer, so students don't learn | **Answer-leak guardrail**: the model isn't given the answer key before attempt 3, and any reply that still contains a solution formula (in English or Spanish, `,` or `;`, any row) is rewritten or replaced. |
| AI costs can run away | Every call is logged with its cost. Past a **daily budget cap**, students get the checker's own Spanish feedback instead. |
| API outages break the app | No key, budget hit or API error all fall back to code feedback. The app never stops working. |
| No idea if students are learning | **Admin page**: students, pass rate per lesson, attempts to pass, most common mistakes, AI cost per student, leaks blocked. |

## Lessons (v1)

1. **SUMA, PROMEDIO y MAX**: a taquería's monthly sales
2. **Referencias absolutas ($)**: sales tax for a bakery
3. **La función SI**: overtime hours
4. **BUSCARV**: pulling names and prices from a product catalog

The checker catches the classic beginner mistakes: typed-in numbers instead of formulas, wrong functions, ranges that miss a row, a missing `$` that breaks when dragged down, `>=` vs `>`, BUSCARV without `FALSO`, and lookup tables that shift because they have no `$`.

Formulas are saved in English inside every .xlsx (`SUM`, `IF`), whatever language the student's Excel shows (`SUMA`, `SI`). The checker reads them that way and accepts any correct approach (for example `MAX` instead of `SI`, or `INDICE/COINCIDIR` instead of `BUSCARV`). The tutor always talks in Spanish function names.

## Run it

```bash
python3 -m pip install -r requirements.txt
export ANTHROPIC_API_KEY=your-key       # optional: without it, code feedback only
export ADMIN_PASSWORD=choose-one        # for the Admin page
streamlit run app.py
```

Optional settings (environment variables):

| Variable | Default | What it does |
|---|---|---|
| `TUTOR_MODEL` | `claude-haiku-5-5` | Model for the tutor |
| `DAILY_BUDGET_USD` | `2.00` | AI spend cap per day |
| `PRICE_IN_PER_MTOK` / `PRICE_OUT_PER_MTOK` | `1.00` / `5.00` | **Set to your model's current prices** so cost tracking is accurate |
| `TUTOR_DB` | `data/tutor.db` | Usage log location |

## Tests and evals

```bash
python3 tests/test_checker.py        # answer keys pass; 10+ real beginner mistakes caught with the right code
python3 tests/test_coach.py          # leak guardrail, budget cap, no-key and API-error fallbacks, cost logging
python3 evals/run_tutor_evals.py -v  # LIVE: 6 mistakes x 2 attempts, scored on leak / Spanish / points to the cell / length
```

## Deploy (free) on Streamlit Community Cloud

1. Push this repo to GitHub.
2. At share.streamlit.io, create an app from the repo with `app.py` as the main file.
3. Under **Settings → Secrets**, add:
   ```toml
   ANTHROPIC_API_KEY = "..."
   ADMIN_PASSWORD = "..."
   DAILY_BUDGET_USD = "2.00"
   ```

**Known limit:** Streamlit Cloud's disk resets when the app restarts, so the SQLite usage log starts over. Before charging students, move the log to a hosted database.

## Project layout

```
app.py               student app (Spanish)
pages/Admin.py       usage, learning and cost dashboard
tutor/lessons.py     lessons, practice workbooks, answer key
tutor/checker.py     deterministic grading + issue codes
tutor/coach.py       AI tutor, leak guardrail, fallbacks, budget cap
tutor/usage.py       SQLite usage and cost log
```
