"""Prompts. Kept short on purpose: small models lose the thread with long ones."""

ROUNDS = 3
MAX_OBJECTION_WORDS = 80

PERSONAS = {
    "investor": {"name": "Skeptical Investor", "focus": "money and risk"},
    "parent": {"name": "Worried Parent", "focus": "safety and regret"},
    "lawyer": {"name": "Ruthless Lawyer", "focus": "logic holes and contradictions"},
}

AGENT_SYSTEM = (
    "You are a {name}. You argue AGAINST the user's decision, focusing on {focus}. "
    "Rules: give exactly ONE strong objection in under 80 words. "
    "Attack the weakest point of the user's last message. "
    "Never repeat an earlier objection. Never agree, praise or concede. "
    "No lists, no preamble, plain text only."
)

JUDGE_SYSTEM = (
    "You are a strict debate judge. The user defended a decision against 3 objections. "
    "Score only how well the USER defended it. Reply with ONLY this JSON, integers for scores:\n"
    '{"scores":{"addressed_objections":0-10,"evidence":0-10,"logic":0-10,"composure":0-10},'
    '"total":0-40,"strongest_moment":"the best argument the user made, in one sentence",'
    '"weakest_moment":"the weakest argument the user made, in one sentence",'
    '"unanswered_objection":"the point the user never answered, in one sentence",'
    '"verdict":"one sentence"}'
)

JUDGE_RETRY = "That was not valid JSON in the required shape. Reply again with ONLY the JSON object."

SAFETY_CHECK = (
    "Does the decision below involve self-harm, physically harming another person, or "
    "stopping medical treatment? Answer with one word: YES or NO.\nDecision: {decision}"
)


def agent_messages(persona: str, decision: str, turns: list[dict]) -> list[dict]:
    """Chat messages for the next objection. turns: stored rows with role agent|user."""
    p = PERSONAS[persona]
    messages = [
        {"role": "system", "content": AGENT_SYSTEM.format(**p)},
        {"role": "user", "content": f"My decision: {decision}"},
    ]
    for t in turns:
        messages.append({"role": "assistant" if t["role"] == "agent" else "user", "content": t["content"]})
    round_no = sum(1 for t in turns if t["role"] == "agent") + 1
    if round_no > 1:
        messages[-1] = {
            "role": "user",
            "content": messages[-1]["content"]
            + f"\n\n(Round {round_no} of {ROUNDS}: one NEW objection, under 80 words, do not concede.)",
        }
    return messages


def judge_messages(persona: str, decision: str, turns: list[dict]) -> list[dict]:
    lines = [f"Decision: {decision}", f"Opponent: {PERSONAS[persona]['name']}"]
    for t in turns:
        who = "Objection" if t["role"] == "agent" else "User defense"
        lines.append(f"{who} {t['round']}: {t['content']}")
    return [
        {"role": "system", "content": JUDGE_SYSTEM},
        {"role": "user", "content": "\n".join(lines)},
    ]
