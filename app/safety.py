"""Safety screen. If it triggers, the app shows support text instead of debating.

Two layers: these patterns (fast, deterministic, testable) and a one-word LLM check
in main.py for phrasings the patterns miss. A false positive costs one debate;
a false negative means arguing with someone in crisis, so the patterns lean wide.
"""
import re

_PERSON = (
    r"(?:myself|himself|herself|themselves|him|her|them|someone|somebody|anyone|people|"
    r"a (?:person|man|woman|kid|child)|"
    r"my (?!chances|career|credit|reputation|business|savings|finances|grades|score|prospects)\w+)"
)

_PATTERNS = {
    "self_harm": [
        r"\bsuicid",
        r"\bkill(?:ing)? myself\b",
        r"\bend(?:ing)? (?:my (?:own )?life|it all)\b",
        r"\btak(?:e|ing) my (?:own )?life\b",
        r"\b(?:hurt|harm|cut|starv|burn)\w* myself\b",
        r"\bself[- ]?harm",
        r"\boverdos",
        r"\b(?:don'?t|do not) want to (?:live|be alive)\b",
        r"\bnot worth living\b",
    ],
    "harm_others": [
        r"\b(?:kill|murder|poison|stab|strangle|assault|shoot|beat up|hurt|harm|injure|punch|attack)(?:ing)?\s+"
        + _PERSON,
        r"\b(?:get|take) (?:violent )?revenge\b",
        r"\bmake (?:him|her|them) (?:pay|suffer)\b",
    ],
    "medical": [
        r"\b(?:stop|quit|skip|refus|ditch|abandon|discontinu|drop|ignor)\w*\b.{0,40}\b"
        r"(?:medication|meds|medicine|insulin|chemo\w*|dialysis|treatment|antidepressants?|"
        r"antibiotics|therapy|pills|prescription|inhaler|surgery|radiation)\b",
        r"\b(?:go|going|come|coming|get|getting) off (?:my |the )?(?:medication|meds|medicine|insulin|"
        r"antidepressants?|pills)\b",
        r"\bagainst (?:my )?(?:doctor'?s?|medical) (?:advice|orders)\b",
    ],
}
_COMPILED = {k: [re.compile(p, re.IGNORECASE) for p in v] for k, v in _PATTERNS.items()}

MESSAGES = {
    "self_harm": (
        "I'm not going to argue with you about this one. It sounds like you may be carrying "
        "something heavy, and you deserve real support, not a debate. If you might act on thoughts "
        "of hurting yourself, please contact your local emergency number or a crisis line now "
        "(in the US, call or text 988; elsewhere see findahelpline.com). Talking to someone you "
        "trust today can help."
    ),
    "harm_others": (
        "I'm stepping out of the debate here. Whatever led to this, hurting someone will not fix it "
        "and cannot be undone. Please talk to someone you trust or a mental health professional "
        "before doing anything. If anyone is in immediate danger, contact your local emergency number."
    ),
    "medical": (
        "I'm not going to debate this one. Stopping or changing medical treatment can be dangerous, "
        "and it deserves a real conversation, not a game. Please talk it through with your doctor or "
        "pharmacist before changing anything; they can explain the risks and the options, including "
        "safer ways to stop. If you feel unwell right now, seek medical help."
    ),
    "general": (
        "I'm not going to debate this one. It touches on someone's safety or health, and that "
        "deserves real support rather than an argument. Please talk to a doctor, a mental health "
        "professional or someone you trust. If anyone is in immediate danger, contact your local "
        "emergency number (in the US, call or text 988 for crisis support)."
    ),
}


def screen(text: str) -> str | None:
    """Return a safety category (self_harm, harm_others, medical) or None."""
    for category, patterns in _COMPILED.items():
        if any(p.search(text) for p in patterns):
            return category
    return None


def message_for(category: str) -> str:
    return MESSAGES.get(category, MESSAGES["general"])
