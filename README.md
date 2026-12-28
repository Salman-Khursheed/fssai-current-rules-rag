# FSSAI Current Rules

Ask a question about India's food rules and get an answer based on the rule that applies **now**, with the order that proves it.

**Information only, not legal advice.** Orders as of 27 December 2026.

## The problem

FSSAI, India's food regulator, changes its rules by issuing new orders. The old ones stay online, often with nothing to show they are dead.

For example, in 2022 and 2024 FSSAI let drink makers use "ORS" in a brand name if the label carried a warning. On 14 October 2025 it withdrew that permission. A search for "ORS brand name" still finds the old orders, and an answer built on them would be wrong.

## How it works

```mermaid
flowchart LR
    A[Orders from the<br>FSSAI website] --> B[PDF to text,<br>with OCR for scans]
    B --> C[LLM lists which older<br>orders each one changes,<br>quoting the sentence]
    C --> D[Code checks the quote<br>and matches the order]
    D --> E[Code works out<br>each order's status]
    Q[Question] --> S[Word search +<br>meaning search]
    S --> T[Timeline adds the<br>orders that changed them]
    E --> T
    T --> L[LLM writes a<br>cited answer]
```

The LLM reads and writes. It does not decide what is still in force: plain code does that from links whose quoted sentence was found in the order. If nothing newer is found, the page says "no later change found", never "still valid".

- 1,456 orders on FSSAI's list, 382 in scope, 365 with readable text (many are poor scans)
- 206 checked links between orders in scope
- Questions in English, Hindi and Telugu

## Results

Three systems answered the same 59 questions with the same model (Claude Sonnet 5.6) and the same instructions. Code, prompts and questions were frozen first (tag `eval-v1`), and the test was run once.

| System | Correct | Outdated rule given as current | Wrongly declined |
|---|---|---|---|
| A: the three newest orders found | 50 of 59 (85%) | 3 of 30 | 6 of 46 |
| B: all orders found, with dates | 55 of 59 (93%) | 4 of 30 | 0 of 46 |
| **C: B plus the timeline** | **57 of 59 (97%)** | **2 of 30** | **0 of 46** |

The 30 are questions whose rule has changed, 7 of them in Hindi or Telugu. On the 23 English ones, the measure planned as the headline, the counts are 2, 2 and 1. All three systems declined all 13 questions that the orders cannot answer.

**What this shows, and what it does not**

- C was better than A. 95% interval for the difference in correct answers: 4 to 22 points.
- C was **not shown to be better than B**: 0 to 9 points, from a difference of two questions. When search finds both the old and the new order, a good model usually works out which one applies without help.
- The timeline helped where search missed the newer order. B gave an outdated answer on a brand-name deadline that had been extended, and on whisky import clearance asked in Hindi (300 days instead of 365).

**Where C failed.** Both wrong answers were one question, in English and Telugu: "Can I renew for five years or only one?" In March 2026 licences became permanently valid, but that document does not name the orders it overtakes, so there was no link to follow. The same gap gave a wrong turnover limit in a practice question. I fixed it after the test with `labels/added_links.csv`, where each added link must quote a sentence found in the newer order. The scores above do **not** include that fix.

### How far to trust these numbers

- **No human checked the labels, questions or grades.** A second AI model (Claude Opus 5.6) wrote the questions and expected answers, settled links the code could not match, and graded the answers with system names hidden. It belongs to the same family as the model being tested, so the two may share blind spots.
- **The questions may favour C.** They were written after the timeline had been seen, so they lean towards changes the project already knew about.
- **One expected answer was wrong.** The renewal answer was itself out of date. It was corrected after the run but before the system names were revealed, and all three systems were marked wrong on it.
- **The scorer was corrected at the same point**, so translated questions that cannot be answered count as unanswerable.
- **One final question shares an order with a practice question** (turnover limits).
- **The test is small.** Expect a different set of questions to move these figures by several points.

Link extraction was checked on 60 random orders against labels made by the second model before it saw the output. All 17 matched links pointed to the right order, and 17 of the 23 expected targets were found. This was before unmatched links were settled.

## Known limits

- 17 orders in scope have dead links on FSSAI's site and could not be read. One example is the later extensions of the pan masala warning rule.
- Only orders and advisories are covered. Regulations published in the Gazette can change a rule without appearing here.
- An order that ends older ones without naming them is missed unless someone adds the link.
- "Partly changed" also covers harmless renewals.
- The live demo would use a different model (gpt-oss-120b through Groq), which has not been measured.

## Run it

Needs Python 3.12 or later. The page works straight away with saved answers:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m streamlit run app.py
```

Check the published scores from the saved grades, or run the tests:

```powershell
.venv\Scripts\python -m fssai_rules.evaluate score final
.venv\Scripts\python -m pytest
```

To rebuild everything you need Windows (for OCR) and [Claude Code](https://claude.com/claude-code), signed in. The model runs use your own plan's limits, and a stopped run carries on where it left off.

First save FSSAI's own order lists. Open its [advisories](https://www.fssai.gov.in/food-law/advisories) and [archive](https://www.fssai.gov.in/food-law/advisories-archive) pages, find the scripts named `Advisories-<code>.js` and `AdvisoryArchive-<code>.js` in the browser's network tab, and save them as `data/raw/<date>/advisories.js` and `data/raw/<date>/archive.js`.

```powershell
.venv\Scripts\python -m fssai_rules.fetch
.venv\Scripts\python -m fssai_rules.read_text
.venv\Scripts\python -m fssai_rules.extract --limit 400
.venv\Scripts\python -m fssai_rules.evaluate run build
.venv\Scripts\python -m fssai_rules.demo
```

`evaluate run final` skips answers already in `results/final_answers.csv`. To test from scratch, move that file and `final_to_grade.csv` away, then use `run final`, `sheet final`, fill in the grades and use `score final`.

For live questions on the page, set `GROQ_API_KEY` after building the database.

FSSAI's PDFs and their text are not in this repository, because its website asks for permission before material is reproduced. The page links to the originals and quotes only the sentences that changed a rule.

## Built with

Python, SQLite, PyMuPDF, BM25, multilingual-e5-small, Streamlit and pytest.
