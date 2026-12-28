from fssai_rules.load import warn_unsettled

from .conftest import make_link


def test_unsettled_links_are_reported(capsys):
    warn_unsettled([make_link("a", state="verified"), make_link("b", state="needs_review")])
    message = capsys.readouterr().err
    assert message.startswith("1 link") and "fssai_rules.verify" in message


def test_nothing_is_said_when_every_link_is_settled(capsys):
    warn_unsettled([make_link("a", state="verified")])
    assert capsys.readouterr().err == ""
