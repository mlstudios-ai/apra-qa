"""Eval dataset loading + refusal classification."""

from pathlib import Path

from app.eval.dataset import is_refusal_answer, load_eval_set

CSV = (
    "#,Question,Answer\n"
    '1,"What is APS 110?","APS 110 is the capital adequacy standard."\n'
    '2,"How do I bake a cake?","I don\'t have the information to answer this."\n'
)


def test_is_refusal_answer() -> None:
    assert is_refusal_answer("I don't have the information to answer this.")
    assert not is_refusal_answer("APS 110 sets minimum capital ratios.")


def test_load_eval_set_classifies_rows(tmp_path: Path) -> None:
    p = tmp_path / "test.csv"
    p.write_text(CSV, encoding="cp1252")
    questions = load_eval_set(p)
    assert len(questions) == 2
    by_id = {q.id: q for q in questions}
    assert by_id["1"].kind == "in_corpus"
    assert by_id["2"].kind == "refuse"
    assert by_id["1"].question == "What is APS 110?"
