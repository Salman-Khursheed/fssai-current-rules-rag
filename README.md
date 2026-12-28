# FSSAI Current Rules: an LLM and RAG project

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

- 1,456 orders on FSSAI's list, 383 in scope, 366 with readable text (many are poor scans)
- 188 checked links from one order to another, plus 42 to regulations
- Questions in English, Hindi and Telugu

## Results

Three systems answered the same 59 questions with the same model (Claude Sonnet 5.6) and the same instructions. Code, prompts and questions were frozen first (tag `eval-v1`), and the test was run once, on 382 orders.

| System | Correct | Outdated rule given as current | Wrongly declined | Orders shown, on average |
|---|---|---|---|---|
| A: the three newest orders found | 49 of 59 (83%) | 4 of 31 | 6 of 46 | 3.0 |
| B: the orders behind the 8 best matches, with dates | 54 of 59 (92%) | 4 of 31 | 0 of 46 | 5.0 |
| **C: B plus the timeline** | **56 of 59 (95%)** | **3 of 31** | **0 of 46** | 7.9 |

The 31 are questions whose rule has changed, 7 of them in Hindi or Telugu. On the 24 English ones, the measure planned as the headline, the counts are 3, 2 and 2. All three systems declined all 13 questions that the orders cannot answer.

**What this shows, and what it does not**

- C was better than A. 95% interval for the difference in correct answers: 4 to 22 points.
- C was **not shown to be better than B**: 0 to 9 points, from a difference of two questions. When search finds both the old and the new order, a good model usually works out which one applies without help.
- C also saw more: about 32,000 characters per question against 21,000 for B, because the timeline adds linked orders. This test cannot tell whether the extra orders or the status labels helped. Giving B as many orders would be the next experiment.
- The timeline helped where search missed the newer order. B gave an outdated answer on a brand-name deadline that had been extended, and on whisky import clearance asked in Hindi (300 days instead of 365).

**Where C failed.** Three wrong answers, from two rules, and every system got them wrong:

- "Can I renew for five years or only one?", in English and Telugu. In March 2026 licences became permanently valid, but that document does not name the orders it overtakes, so there was no link to follow.
- "What certificate must a foreign maker of bottled water have?" BIS certification stopped being compulsory in October 2024. The order saying so was not in the project's scope, so no system could see it.

### Changed after the test

The scores above do **not** include these changes, and the new version has not been tested again:

- `labels/added_links.csv` links 28 older orders to three newer ones that overtook them without naming them (turnover limits, renewals, BIS certification). Each link must quote a sentence found in the newer order.
- The missing BIS order is now in scope.
- A change made by an order that was itself withdrawn no longer counts, and an order that only extends or explains dead orders is now "uncertain".

### How far to trust these numbers

- **No human checked the labels, questions or grades.** Claude Opus 5.6, which also wrote the code, wrote the questions and expected answers, settled links the code could not match, and graded the answers. It belongs to the same family as the model being tested, so the two may share blind spots.
- **Grading was not perfectly blind.** System names were hidden, but C's answers mention order status more often and can sometimes be recognised.
- **The questions may favour C.** They were written after the timeline had been seen, so they lean towards changes the project already knew about.
- **Two expected answers were wrong**, because they were out of date themselves. The renewal answer was corrected before the system names were revealed. The bottled water answer was found by a later review, after they were known. All three systems were marked wrong on both. B's water answer had warned that the rule might have ended, so it is not counted as giving an outdated rule. `results/final_to_grade.csv` still shows the original expected answers.
- **The scorer was corrected before the system names were revealed**, so translated questions that cannot be answered count as unanswerable.
- **One final question shares an order with a practice question** (turnover limits).
- **The test is small.** Expect a different set of questions to move these figures by several points.

Link extraction was checked on 60 random orders against labels made by the second model before it saw the output. All 17 matched links pointed to the right order, and 17 of the 23 expected targets were found. This was before unmatched links were settled. It covers only links from one order to another that a reader could trace, not rules that end without saying which orders they end.

## Known limits

- 17 orders in scope have dead links on FSSAI's site and could not be read. One example is the later extensions of the pan masala warning rule.
- Scope was chosen by topic from order titles, so a relevant order can be missed, as the BIS one was.
- Only orders and advisories are covered. Regulations published in the Gazette can change a rule without appearing here.
- An order that ends older ones without naming them is missed unless someone adds the link.
- "Partly changed" also covers harmless renewals, and orders whose last extension has already run out.
- The live demo would use a different model (gpt-oss-120b through Groq), which has not been measured.

## Correctness fixes after the frozen evaluation

- **Timeline.** A change enters the historical timeline once the source order is dated on or before the cutoff and any explicit effective date has arrived. Related-order expansion uses the same cutoff. Deadline calculations use whole-order extensions from sources that have not been withdrawn. The end date remains inclusive.
- **Relationship verification.** Exact quote matching uses word boundaries. OCR-tolerant matching checks the full quote against the aligned source passage. A date in an order's title counts only when its printed date is unknown or within seven days of it, and two orders that fit equally well are left for review. Automatic matches, review decisions and manually added links check that an order does not target itself or a later order. Review decisions can still name multiple targets.
- **Retrieval and citations.** Empty indexes return no hits, and identical search expansions are ranked once. The answer request uses a single retrieval result to build the prompt and check citations. It declines when no orders are available or an inline order reference is missing from the verified citation list. The page uses those verified answer IDs to display sources. These checks verify order identity and prompt membership. Claim-level support still requires reading the cited orders.
- **Evaluation.** A resumable answer file may contain a subset of the expected question and system pairs. Blinding and scoring require exactly one row per pair, and scoring also requires unique row numbers and a matching key. Blank, whitespace-only and missing order labels count as empty.

The published evaluation still describes the frozen `eval-v1` run. The scorer reproduces the published metrics from the saved grades. Measuring answer quality after these fixes requires a new run and grading.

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
.venv\Scripts\python -m fssai_rules.verify
.venv\Scripts\python -m fssai_rules.evaluate run build
.venv\Scripts\python -m fssai_rules.demo
```

Once the database exists, you can ask your own question:

```powershell
.venv\Scripts\python -m fssai_rules.ask "Can I put a brand name in capitals on the front of my pack?"
```

`verify` writes links that the code could not match to `labels/review.csv`. The decisions there are tied to the model's exact wording, so a fresh extraction can leave some to settle again. Later commands print how many are waiting. If you save a newer order list, change `AS_OF` in `fssai_rules/config.py` too.

`evaluate run final` skips answers already in `results/final_answers.csv`. To test from scratch, move that file and `final_to_grade.csv` away, then use `run final`, `sheet final`, fill in the grades and use `score final`.

For live questions on the page, set `GROQ_API_KEY` after building the database.

FSSAI's PDFs and their text are not in this repository, because its website asks for permission before material is reproduced. The page links to the originals and quotes the sentences that changed a rule. `labels/review.csv` and `labels/claude_links.csv` hold short quotes of the same kind.

## Built with

Python, SQLite, PyMuPDF, BM25, multilingual-e5-small, Streamlit and pytest.
