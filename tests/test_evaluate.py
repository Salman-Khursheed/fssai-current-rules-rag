import pandas as pd
import pytest

from fssai_rules.evaluate import collect_answers, make_blind_sheet, paired_interval, per_question, score

QUESTIONS = pd.DataFrame([
    dict(id="q1", pair_id="p1", type="changed", language="en", question="Q1", expected_answer="E1", correct_orders="new1", dead_orders="old1"),
    dict(id="q2", pair_id="p2", type="changed", language="en", question="Q2", expected_answer="E2", correct_orders="new2", dead_orders="old2"),
    dict(id="q3", pair_id="p3", type="unanswerable", language="en", question="Q3", expected_answer="E3", correct_orders="", dead_orders=""),
    dict(id="q4", pair_id="p1", type="translated", language="hi", question="Q4", expected_answer="E1", correct_orders="new1", dead_orders="old1"),
])


def answers():
    return pd.DataFrame([dict(question_id=q, system=s, answer=f"answer {q}", citations="o1")
                         for q in QUESTIONS.id for s in "ABC"])


def graded(stale=("no",) * 12, **fixed):
    sheet, key = make_blind_sheet(answers(), QUESTIONS, seed=1)
    joined = sheet.merge(key, on="row")
    sheet["stale"] = ["yes" if (q, s) in stale else "no" for q, s in zip(joined.question_id, joined.system)]
    for column in ("correct", "citation_supports", "declined"):
        sheet[column] = fixed.get(column, "yes")
    return sheet, key


def test_blind_sheet_hides_the_system_and_shuffles():
    sheet, key = make_blind_sheet(answers(), QUESTIONS, seed=1)
    assert "system" not in sheet.columns and "question_id" not in sheet.columns
    assert list(key.sort_values("row").question_id) != list(answers().question_id)
    assert sorted(zip(key.question_id, key.system)) == sorted(zip(answers().question_id, answers().system))
    assert (sheet[["stale", "correct", "citation_supports", "declined"]] == "").all().all()


def test_same_seed_gives_the_same_order():
    first, second = (make_blind_sheet(answers(), QUESTIONS, seed=5)[1] for _ in range(2))
    assert first.equals(second)


def value(result, system, measure, column="rate"):
    return result[(result.system == system) & (result.measure == measure)][column].item()


def test_stale_rate_divides_only_by_changed_questions():
    sheet, key = graded(stale={("q1", "A"), ("q3", "A")})
    result = score(sheet, key, QUESTIONS)
    assert value(result, "A", "stale") == 0.5 and value(result, "A", "stale", "n") == 2
    assert value(result, "C", "stale") == 0


def test_declining_is_right_only_when_the_orders_do_not_answer():
    sheet, key = graded(declined="yes")
    result = score(sheet, key, QUESTIONS)
    assert value(result, "A", "declined_rightly") == 1 and value(result, "A", "declined_rightly", "n") == 1
    assert value(result, "A", "declined_wrongly") == 1 and value(result, "A", "declined_wrongly", "n") == 3


@pytest.mark.parametrize("bad", ["", "maybe", None])
def test_ungraded_row_is_an_error(bad):
    sheet, key = graded()
    sheet.loc[0, "correct"] = bad
    with pytest.raises(ValueError, match="row"):
        score(sheet, key, QUESTIONS)


def test_missing_row_is_an_error():
    sheet, key = graded()
    with pytest.raises(ValueError):
        score(sheet.iloc[1:], key, QUESTIONS)


def test_grades_can_be_typed_in_any_case():
    sheet, key = graded(correct=" Yes ")
    assert value(score(sheet, key, QUESTIONS), "A", "correct") == 1


def test_identical_systems_have_no_difference():
    assert paired_interval([1, 0, 1], [1, 0, 1], ["a", "b", "c"]) == (0.0, 0.0)


def test_interval_covers_the_difference_and_is_repeatable():
    a, b, pairs = [0, 0, 0, 1] * 5, [1, 1, 0, 1] * 5, list(range(20))
    low, high = paired_interval(a, b, pairs)
    assert low < -0.5 < high < 0
    assert paired_interval(a, b, pairs) == (low, high)


def test_translated_question_is_resampled_with_its_original():
    # One pair holding both rows: every resample is the same, so there is no spread at all.
    assert paired_interval([1, 0], [0, 0], ["p", "p"]) == (0.5, 0.5)


def test_per_question_lines_systems_up():
    sheet, key = graded(stale={("q1", "A")})
    table = per_question(sheet, key, QUESTIONS, "stale")
    assert list(table.id) == ["q1", "q2"]
    assert list(table.A) == [1, 0] and list(table.C) == [0, 0]


def test_collect_answers_runs_every_system_and_can_resume(tmp_path):
    from fssai_rules.llm import LimitReached
    from fssai_rules.models import Answer

    calls = []

    def ask_one(system, question):
        if len(calls) == 4:
            raise LimitReached("limit")
        calls.append((system, question))
        return Answer(True, "a", citations=["o1", "o2"])

    path = tmp_path / "answers.csv"
    with pytest.raises(LimitReached):
        collect_answers(QUESTIONS, ask_one, path)
    assert len(pd.read_csv(path)) == 4
    calls.clear()
    result = collect_answers(QUESTIONS, lambda s, q: calls.append(s) or Answer(True, "a"), path)
    assert len(result) == 12 and len(calls) == 8


def test_a_translated_question_counts_by_what_it_asks():
    questions = pd.DataFrame([
        dict(id="t1", pair_id="p1", type="translated", correct_orders="", dead_orders=""),
        dict(id="t2", pair_id="p2", type="translated", correct_orders="new", dead_orders="old")])
    rows = [(1, "t1", "A", "no", "yes"), (2, "t1", "B", "no", "yes"), (3, "t1", "C", "no", "yes"),
            (4, "t2", "A", "yes", "no"), (5, "t2", "B", "no", "no"), (6, "t2", "C", "no", "no")]
    sheet = pd.DataFrame([dict(row=r, stale=s, correct="no", citation_supports="no", declined=d) for r, _, _, s, d in rows])
    key = pd.DataFrame([dict(row=r, question_id=q, system=x) for r, q, x, _, _ in rows])
    table = score(sheet, key, questions).set_index(["system", "measure"])
    assert table.loc[("A", "declined_rightly"), ["count", "n"]].tolist() == [1, 1]
    assert table.loc[("A", "declined_wrongly"), ["count", "n"]].tolist() == [0, 1]
    assert table.loc[("A", "stale"), "n"] == 0
    assert table.loc[("A", "stale_with_translations"), ["count", "n"]].tolist() == [1, 1]
