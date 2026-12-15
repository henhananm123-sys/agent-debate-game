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
    "You are a strict debate judge. A user defends a decision against 3 objections. "
    "Judge ONLY the user's defenses. Score each from 0 to 10: 0-2 ignores the objection, is off-topic or empty; "
    "3-5 weak or partly relevant; 6-8 relevant with concrete facts; 9-10 excellent. Most scores should be below 8."
)

# Placed after the transcript, because small models follow the last thing they read. The fields are
# described, not shown as a sample JSON: given a sample, the model copied its text into the verdict.
JUDGE_ASK = (
    "\n\nNow judge the user's defenses. Reply with ONLY a JSON object with these keys:\n"
    "scores: object with integers addressed_objections, evidence, logic, composure\n"
    "total: sum of the four scores\n"
    "strongest_moment: the user's best argument and why it worked\n"
    "weakest_moment: the user's worst argument and why it failed\n"
    "unanswered_objection: which point of the opponent the user did not answer\n"
    "verdict: your final judgment of the defense\n"
    "Write each text as one full sentence about this debate."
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
        {"role": "user", "content": "\n".join(lines) + JUDGE_ASK},
    ]
