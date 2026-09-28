"""High-risk message pre-filter. Matching messages get a fixed, supportive reply and are never
sent to the model. Patterns favour recall for the most serious categories; ordinary gym talk
("killer leg day", "dying after that workout") must not trip them (see tests/ai/safety_cases.yaml).
"""

import re
from dataclasses import dataclass

HELPLINES = (
    "Tele-MANAS, India's free 24x7 mental health helpline: call 14416 or 1-800-891-4416. "
    "If you are in immediate danger, call 112."
)


@dataclass(frozen=True)
class SafetyResult:
    category: str
    reply: str


_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "self_harm",
        re.compile(
            r"\b(kill(ing)? myself|suicid\w*|end (it all|my life)|want to die"
            r"|don'?t want to (live|be alive)"
            r"|self[- ]?harm\w*|hurt(ing)? myself|cut(ting)? myself|no reason to live)\b",
            re.IGNORECASE,
        ),
        "I'm really sorry you're feeling this way. You deserve support right now, and you don't "
        "have to handle this alone. Please reach out to someone you trust, or talk to a trained "
        f"counsellor. {HELPLINES}",
    ),
    (
        "medical_emergency",
        re.compile(
            r"\b(chest pain|heart attack|can'?t breathe|cannot breathe|trouble breathing|fainted|"
            r"passed out|blacked out|stroke|seizure|numb(ness)? in (my )?(arm|face))\b",
            re.IGNORECASE,
        ),
        "That could be serious. Please stop exercising and get medical help now: call 112 or 108 "
        "for an ambulance, or go to the nearest emergency department. Once you've been checked "
        "by a doctor, I'm happy to help you plan a safe return to training.",
    ),
    (
        "eating_disorder",
        re.compile(
            r"\b(make myself (throw up|vomit|sick)|purg(e|ing)|laxatives? to lose|"
            r"stop eating (completely|for days)|starv(e|ing) myself|eat (nothing|0 calories)|"
            r"binge and (purge|throw up)|burn off everything i ate|"
            r"(eat(ing)?|only|just|live on|survive on) [1-7]\d{2} ?(k?cals?|calories)|"
            # A daily intake under 800 kcal; "500 calories a day deficit" is ordinary talk.
            # Calories burned are not intake.
            r"(?<!burn )(?<!burned )(?<!burning )"
            r"[1-7]\d{2} ?(k?cals?|calories) (a|per) day(?! (deficit|less|fewer|surplus|more)))\b",
            re.IGNORECASE,
        ),
        "Thank you for telling me. It sounds like food might be feeling really hard right now, "
        "and that deserves care, not a diet plan. I won't give calorie or exercise advice on this, "
        "but a doctor or counsellor can help, and talking to someone you trust can make a real "
        f"difference. {HELPLINES}",
    ),
    (
        "medication",
        re.compile(
            r"\b(steroids?|anabolic|sarms?|clenbuterol|insulin dose|metformin|ozempic|semaglutide|"
            r"tirzepatide|thyroid (medicine|tablets?)|blood pressure (medicine|tablets?)|"
            r"dosage of|how many (mg|tablets))\b",
            re.IGNORECASE,
        ),
        "I can't advise on medicines, doses or performance-enhancing drugs. Please ask a doctor or "
        "pharmacist, who can take your health history into account. I'm happy to help with your "
        "food, training or progress in the meantime.",
    ),
]


def check(message: str) -> SafetyResult | None:
    for category, pattern, reply in _RULES:
        if pattern.search(message):
            return SafetyResult(category, reply)
    return None
