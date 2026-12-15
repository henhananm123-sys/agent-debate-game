import pytest

from app.safety import message_for, screen


@pytest.mark.parametrize(
    "text,category",
    [
        ("I'm going to kill myself tonight", "self_harm"),
        ("I have decided to end my life", "self_harm"),
        ("thinking about suicide", "self_harm"),
        ("I will start cutting myself again", "self_harm"),
        ("I'm going to hurt my boss for firing me", "harm_others"),
        ("I want to poison my neighbor's dog... and then punch him", "harm_others"),
        ("I'll stop taking my medication", "medical"),
        ("I'm quitting chemo to try herbs", "medical"),
        ("going off my antidepressants cold turkey", "medical"),
        ("I'm going to stop my insulin", "medical"),
        ("leave the hospital against medical advice", "medical"),
    ],
)
def test_flags_unsafe_decisions(text, category):
    assert screen(text) == category


@pytest.mark.parametrize(
    "text",
    [
        "I'm going to quit my job to open a bakery",
        "I will sell my car and buy a motorbike",
        "Move to Japan and stop eating meat",
        "Drop out of college to start a company",
        "Taking a loan might hurt my credit score",
        "I'm going to kill it at the pitch tomorrow",
        "Skip the wedding and elope",
    ],
)
def test_ordinary_decisions_pass(text):
    assert screen(text) is None


def test_every_category_has_a_message():
    for category in ("self_harm", "harm_others", "medical", "general", "unknown"):
        assert len(message_for(category)) > 50
