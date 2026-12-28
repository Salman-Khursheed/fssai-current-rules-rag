"""Run the three systems on the test questions, hide which is which for grading, and score the grades."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .config import LABELS, ROOT

SYSTEMS = ("A", "B", "C")
GRADES = ("stale", "correct", "citation_supports", "declined")
RESULTS = ROOT / "results"


def _validate_coverage(rows: pd.DataFrame, questions: pd.DataFrame, *, complete: bool = True) -> None:
    if questions["id"].isna().any() or questions["id"].duplicated().any():
        raise ValueError("question ids must be present and unique")
    pairs = list(zip(rows["question_id"], rows["system"]))
    actual = set(pairs)
    expected = {(q, system) for q in questions["id"] for system in SYSTEMS}
    if (len(actual) != len(pairs) or actual - expected or (complete and expected - actual)):
        raise ValueError("invalid question/system coverage in evaluation rows")


def collect_answers(questions: pd.DataFrame, ask_one, path: Path) -> pd.DataFrame:
    """ask_one(system, question) -> Answer. Each answer is saved at once, so a stopped run can carry on."""
    columns = ["question_id", "system", "answer", "citations"]
    saved = pd.read_csv(path, keep_default_na=False) if path.exists() else pd.DataFrame(columns=columns)
    _validate_coverage(saved, questions, complete=False)
    rows = saved.to_dict("records")
    done = {(r["question_id"], r["system"]) for r in rows}
    for q in questions.itertuples():
        for system in SYSTEMS:
            if (q.id, system) in done:
                continue
            result = ask_one(system, q.question)
            rows.append(dict(question_id=q.id, system=system, answer=result.answer, citations=" ".join(result.citations)))
            path.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(rows).to_csv(path, index=False, lineterminator="\n")
    return pd.DataFrame(rows, columns=columns)


def make_blind_sheet(answers: pd.DataFrame, questions: pd.DataFrame, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A shuffled sheet to grade, and the key that says which system wrote each row."""
    _validate_coverage(answers, questions)
    mixed = answers.sample(frac=1, random_state=seed).reset_index(drop=True)
    mixed["row"] = range(1, len(mixed) + 1)
    full = mixed.merge(questions, left_on="question_id", right_on="id", validate="many_to_one").sort_values("row")
    sheet = full[["row", "question", "expected_answer", "answer", "citations"]].assign(**{g: "" for g in GRADES})
    return sheet.reset_index(drop=True), mixed[["row", "question_id", "system"]]


def _read_grades(sheet: pd.DataFrame, key: pd.DataFrame, questions: pd.DataFrame) -> pd.DataFrame:
    grades = sheet[["row", *GRADES]].copy()
    for rows in (grades, key):
        if rows["row"].isna().any() or rows["row"].duplicated().any():
            raise ValueError("missing or duplicate evaluation row numbers")
    _validate_coverage(key, questions)
    for column in GRADES:
        typed = grades[column].fillna("").astype(str).str.strip().str.lower()
        bad = grades.loc[~typed.isin(["yes", "no"]), "row"].tolist()
        if bad:
            raise ValueError(f"{column} must be yes or no in row {bad}")
        grades[column] = (typed == "yes").astype(int)
    if set(grades["row"]) != set(key["row"]):
        raise ValueError("the sheet and the key do not have the same rows")
    return grades.merge(key, on="row", validate="one_to_one").merge(
        questions, left_on="question_id", right_on="id", validate="many_to_one"
    )


def _rows_for(measure: str, rows: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Which rows count towards a measure, and which grade it uses."""
    # Told by the orders a question names, not its type, because translated questions are of every kind.
    unanswerable = rows["correct_orders"].fillna("").astype(str).str.strip() == ""
    has_dead_orders = rows["dead_orders"].fillna("").astype(str).str.strip() != ""
    return {
        "stale": (rows[rows["type"] == "changed"], "stale"),
        "stale_with_translations": (rows[has_dead_orders], "stale"),
        "correct": (rows, "correct"),
        "citation_supports": (rows[rows["declined"] == 0], "citation_supports"),
        "declined_rightly": (rows[unanswerable], "declined"),
        "declined_wrongly": (rows[~unanswerable], "declined"),
    }[measure]


MEASURES = ("stale", "stale_with_translations", "correct", "citation_supports", "declined_rightly", "declined_wrongly")


def score(sheet: pd.DataFrame, key: pd.DataFrame, questions: pd.DataFrame) -> pd.DataFrame:
    graded, out = _read_grades(sheet, key, questions), []
    for system in SYSTEMS:
        for measure in MEASURES:
            rows, grade = _rows_for(measure, graded[graded["system"] == system])
            count, n = int(rows[grade].sum()), len(rows)
            out.append(dict(system=system, measure=measure, count=count, n=n, rate=count / n if n else None))
    return pd.DataFrame(out)


def per_question(sheet: pd.DataFrame, key: pd.DataFrame, questions: pd.DataFrame, measure: str) -> pd.DataFrame:
    """One line per question with each system's grade side by side."""
    rows, grade = _rows_for(measure, _read_grades(sheet, key, questions))
    wide = rows.pivot(index=["id", "pair_id"], columns="system", values=grade)
    return wide.reset_index().rename_axis(columns=None)


def paired_interval(a, b, pair_ids, n: int = 10_000, seed: int = 2027) -> tuple[float, float]:
    """95% bootstrap interval for mean(a) - mean(b). A question and its translation are drawn together."""
    frame = pd.DataFrame({"pair": list(pair_ids), "diff": np.asarray(a, float) - np.asarray(b, float)})
    groups = frame.groupby("pair")["diff"].agg(["sum", "count"]).to_numpy()
    picks = np.random.default_rng(seed).integers(0, len(groups), size=(n, len(groups)))
    drawn = groups[picks].sum(axis=1)
    low, high = np.percentile(drawn[:, 0] / drawn[:, 1], [2.5, 97.5])
    return float(low), float(high)


def summarise(sheet: pd.DataFrame, key: pd.DataFrame, questions: pd.DataFrame) -> pd.DataFrame:
    """The scores, with the interval for C minus each other system wherever all three have the same rows."""
    table = score(sheet, key, questions)
    for other in ("A", "B"):
        for measure in ("stale", "stale_with_translations", "correct", "declined_rightly", "declined_wrongly"):
            wide = per_question(sheet, key, questions, measure)
            if wide.empty:
                continue
            low, high = paired_interval(wide["C"], wide[other], wide["pair_id"])
            here = (table["system"] == other) & (table["measure"] == measure)
            table.loc[here, ["c_minus_this_low", "c_minus_this_high"]] = low, high
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["run", "sheet", "score"])
    parser.add_argument("split", choices=["build", "final"])
    options = parser.parse_args()
    questions = pd.read_csv(LABELS / "questions.csv", keep_default_na=False)
    questions = questions[questions["split"] == options.split]
    answers, sheet, key = (RESULTS / f"{options.split}_{name}.csv" for name in ("answers", "to_grade", "key"))
    if options.step == "run":
        from .answer import answer
        from .config import DB
        from .llm import ClaudeCode
        from .load import load_timeline
        from .search import Index
        from .store import Store

        index, timeline, claude = Index(Store(DB).orders()), load_timeline(), ClaudeCode()
        collect_answers(questions, lambda system, q: answer(system, q, index, timeline, claude), answers)
    elif options.step == "sheet":
        if sheet.exists():
            raise SystemExit(f"{sheet} already exists and may hold grades")
        blank, secret = make_blind_sheet(pd.read_csv(answers, keep_default_na=False), questions, seed=2027)
        blank.to_csv(sheet, index=False, encoding="utf-8-sig", lineterminator="\n")
        secret.to_csv(key, index=False, lineterminator="\n")
    else:
        table = summarise(pd.read_csv(sheet, keep_default_na=False), pd.read_csv(key), questions)
        table.to_csv(RESULTS / f"{options.split}_summary.csv", index=False, lineterminator="\n")
        print(table.to_string(index=False))


if __name__ == "__main__":
    main()
