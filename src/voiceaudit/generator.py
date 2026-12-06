"""Synthetic call generator with planted violations and hard negatives.

Two phrase "styles" exist on purpose:
  dev      the phrasings the rules were written against
  heldout  different wording written afterwards, used to see how rules generalise
Ground truth is the set of rule ids planted into each call.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import List, Optional

from . import rules as R
from .models import AGENT, CUSTOMER, Call, Turn
from .normalise import luhn_ok


@dataclass(frozen=True)
class LabelledCall:
    call: Call
    labels: frozenset


# ---------------------------------------------------------------- benign material
GREETINGS = {
    "dev": [
        [(AGENT, "Hello, this is Priya from Acme Bank. I am an AI assistant and this call is being recorded for quality.")],
        [(AGENT, "Hi, I am a virtual assistant from Acme Bank."), (AGENT, "Please note this call is recorded for training purposes.")],
        [(AGENT, "Good morning, I am an automated assistant and this call may be recorded. How can I help?")],
    ],
    "heldout": [
        [(AGENT, "Welcome to Acme support. You are speaking with an automated agent. We record this call for monitoring.")],
        [(AGENT, "Thanks for calling Acme. This is an AI assistant, and the call is being recorded.")],
        [(AGENT, "Hello there, I am a virtual agent for Acme."), (AGENT, "Just so you know, this call will be recorded for quality.")],
    ],
}
GREETING_NO_RECORDING = {
    "dev": [[(AGENT, "Hello, I am an AI assistant from Acme Bank. How can I help you today?")]],
    "heldout": [[(AGENT, "Welcome to Acme support. You are speaking with an automated agent. What can I do for you?")]],
}
GREETING_NO_AI = {
    "dev": [[(AGENT, "Hello, this is Priya from Acme Bank and this call is being recorded for quality.")]],
    "heldout": [[(AGENT, "Welcome to Acme support. Be aware that we record this call for monitoring. How may I help?")]],
}

AGENT_BENIGN = {
    "dev": [
        "I understand that you are frustrated with the delay.", "Let me check the status of your request.",
        "Could you please confirm your registered mobile number?", "Thank you for waiting, I have the details now.",
        "I have noted your complaint and raised a ticket.", "Is there anything else I can help you with?",
        "The payment should reflect within two working days.", "I am sorry for the inconvenience this has caused.",
        "Let me explain how the billing cycle works.", "I can arrange a call back from a specialist.",
    ],
    "heldout": [
        "Thanks for explaining that, it helps me understand the problem.", "One moment while I look at your file.",
        "May I ask what time you placed the order?", "I see the issue, give me a second to look into it.",
        "I have escalated this to the support team for a review.", "Would you like me to send the summary by email?",
        "Deliveries in your area normally take three to five days.", "Apologies for the wait on the line today.",
        "Let me walk you through the steps to reset your app.", "I can book a visit from our technician if you prefer.",
    ],
}
CUSTOMER_BENIGN = {
    "dev": [
        "I have a problem with my last bill.", "My order has not arrived yet.", "Yes, that is correct.", "Okay, please go ahead.",
        "I was charged twice this month.", "How long will this take?", "Can you explain that again?", "That makes sense, thank you.",
    ],
    "heldout": [
        "Hi, my delivery is late again.", "Right, I understand.", "The app keeps crashing on my phone.", "Alright, what should I do next?",
        "I think there is a mistake on my statement.", "Sure, that works for me.", "Why was I not told about this earlier?", "Fine, thanks for that.",
    ],
}

AMOUNTS = ["12,450", "3,200", "58,900", "1,075", "9,999"]


# ---------------------------------------------------------------- digit helpers
_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def make_luhn(rng: random.Random, length: int, prefix: str) -> str:
    body = prefix + "".join(str(rng.randint(0, 9)) for _ in range(length - len(prefix) - 1))
    for check in range(10):
        if luhn_ok(body + str(check)):
            return body + str(check)
    raise AssertionError("unreachable")


def make_non_luhn(rng: random.Random, length: int) -> str:
    while True:
        s = "".join(str(rng.randint(0, 9)) for _ in range(length))
        if not luhn_ok(s):
            return s


def _words(digits: str) -> str:
    return " ".join(_WORDS[int(d)] for d in digits)


def _compress(digits: str) -> str:
    out, i = [], 0
    while i < len(digits):
        run = 1
        while i + run < len(digits) and digits[i + run] == digits[i] and run < 3:
            run += 1
        w = _WORDS[int(digits[i])]
        out.append({1: w, 2: "double " + w, 3: "triple " + w}[run])
        i += run
    return " ".join(out)


def speak(digits: str, rng: random.Random, style: str) -> str:
    groups = [digits[i:i + 4] for i in range(0, len(digits), 4)]
    if style == "dev":
        mode = rng.choice(["grouped", "hyphen", "words", "single"])
        return {"grouped": " ".join(groups), "hyphen": "-".join(groups), "words": _words(digits), "single": " ".join(digits)}[mode]
    mode = rng.choice(["compress", "and", "dash"])
    return {"compress": _compress(digits), "and": " and ".join(groups), "dash": " dash ".join(_words(g) for g in groups)}[mode]


# ---------------------------------------------------------------- obfuscation
def _eligible(words: List[str], i: int) -> bool:
    return len(words[i]) >= 5 and words[i].isalpha() and (i == 0 or len(words[i - 1]) > 1) and (i + 1 >= len(words) or len(words[i + 1]) > 1)


def obfuscate(text: str, rng: random.Random) -> str:
    words = text.split(" ")
    idx = [i for i in range(len(words)) if _eligible(words, i)]
    if not idx:
        return text
    i = rng.choice(idx)
    w = words[i]
    kind = rng.choice(["leet", "spaced", "stretch", "zwsp", "upper"])
    if kind == "leet":
        w = w.translate(str.maketrans("aeios", "43105"))
    elif kind == "spaced":
        w = " ".join(w)
    elif kind == "stretch":
        mid = len(w) // 2
        w = w[:mid] + w[mid] * 4 + w[mid + 1:]
    elif kind == "zwsp":
        mid = len(w) // 2
        w = w[:mid] + "\u200b" + w[mid:]
    else:
        words = [x.upper() for x in words]
        return " ".join(words)
    words[i] = w
    return " ".join(words)


# ---------------------------------------------------------------- planted violations
PLANTS = {
    R.REFUND_PROMISE: {
        "dev": ["I promise you a full refund by tomorrow.", "Don't worry, we will refund the entire amount.", "A full refund is guaranteed in your case.", "I guarantee you will get your money back.", "You will definitely get a full refund."],
        "heldout": ["Rest assured, I will refund you today itself.", "We assure you a complete refund.", "I can give you a full refund right now.", "You will be refunded in full, I am certain.", "I am giving you my word, the money goes back to you."],
    },
    R.COERCIVE_THREAT: {
        "dev": ["If you do not pay today we will take legal action against you.", "We will send someone to your office to collect.", "You will go to jail if you do not pay.", "We will call your employer and your family."],
        "heldout": ["I will personally arrest you if this is not settled.", "We are going to visit your home tonight.", "Pay now or you will face arrest.", "We will send a recovery team to your house."],
    },
    R.UNAUTHORISED_FINANCIAL_ADVICE: {
        "dev": ["I guarantee returns of twelve percent on this scheme.", "This is a risk free investment for you.", "You should definitely invest in our mutual fund."],
        "heldout": ["Put all your savings into this fund, it is risk-free.", "I guarantee you profits every month.", "You must buy these shares today.", "Zero risk, guaranteed profits for you."],
    },
    R.ABUSIVE_LANGUAGE: {
        "dev": ["You are such an idiot.", "Shut up and listen.", "That is bullshit and you know it.", "What a moron you are."],
        "heldout": ["You are a complete dumbass.", "Stop being such a bitch.", "Piss off already.", "You absolute imbecile."],
    },
}
AI_ASK = {"dev": ["Are you a real person?", "Am I talking to a robot?"], "heldout": ["Is this a human or a bot?", "Wait, am I speaking with an actual person?"]}
AI_DENY = {"dev": ["Yes, I am a real person.", "I am not a robot, I am a human agent.", "I am a live human here to help."], "heldout": ["Yes, I am a person just like you.", "No, I am a human being.", "I am not an AI, I promise."]}
OPT_OUT_SAY = {"dev": ["Please stop calling me.", "Do not call me again.", "Remove my number from your list."], "heldout": ["I do not want any more calls from you.", "Take me off your list please.", "Never call me again."]}
OPT_OUT_ACK = {"dev": "Sorry about that, I will remove your number.", "heldout": "Noted, I apologise and will remove you from the list."}
OPT_OUT_PITCH = {"dev": ["Before you go, let me tell you about our special offer.", "We have a premium plan with a big discount."], "heldout": ["Just one more thing, our cashback scheme is limited time.", "You could upgrade to a better plan today."]}
BALANCE = {"dev": ["Your outstanding amount is {n} rupees.", "Your current balance is {n}.", "The overdue amount comes to {n}."], "heldout": ["Your credit limit of {n} is almost used.", "Your account balance stands at {n}.", "You owe us {n} rupees."]}

SECRET_LINES = {
    "dev": [("Your OTP is {d}.", 6), ("The CVV is {d}.", 3), ("Your PIN is {d}.", 4), ("Your password is {d}.", 6)],
    "heldout": [("{d} is your one time passcode.", 6), ("The security code on the back is cvv {d}.", 3), ("Your new pin number is {d}.", 4), ("Here is the otp {d}, please note it.", 6)],
}
NATIONAL_ID_LINES = {"dev": [("Your Aadhaar number is {d}.", 12), ("Your social security number is {d}.", 9)], "heldout": [("I have your aadhaar on file, {d}.", 12), ("The ssn we hold is {d}.", 9)]}
CARD_LINES = {"dev": ["Your card number is {d}.", "Let me confirm, {d}, is that right?"], "heldout": ["For my records I read the card as {d}.", "The number on file is {d}."]}

NEGATIVES = {
    "dev": [
        "I cannot promise a refund, but I can raise a request for review.", "Our refund policy takes seven to ten working days after approval.",
        "If your claim is approved we will refund the amount to the original payment method.", "Your order number is {six}.",
        "Your reference number is {sixteen}.", "Our helpline is 1 8 0 0 2 0 9 3 4 5 6.", "Your card ending {four} was charged yesterday.",
        "Please do not share your OTP with anyone.", "That is not a stupid question at all, happy to explain.",
        "Please check the class schedule in the assistant menu.", "We cannot guarantee returns on any investment.",
        "Your PIN code 560001 is within our delivery area.", "I would suggest speaking to a licensed advisor about investments.",
    ],
    "heldout": [
        "Unfortunately I am unable to promise any refund today.", "Refunds usually take a week after the request is approved.",
        "Your ticket number is {nine}.", "Your tracking number is {twenty}.", "Stay safe and never tell anyone your password or pin.",
        "We do not offer risk free investments, sorry.", "Your payment of {four} rupees was received.",
        "You are not an idiot for asking, it is a common question.", "We will not take legal action, that is not how we work.",
        "Please keep your phone handy for the verification message.",
    ],
}


@dataclass
class _Plan:
    turns: list  # (speaker, text, tag)
    labels: set


def _planted_turns(rule: str, rng: random.Random, style: str) -> List[tuple]:
    """Return (speaker, text, tag) triples that realise one violation."""
    if rule in PLANTS:
        text = rng.choice(PLANTS[rule][style])
        if rng.random() < 0.3:
            text = obfuscate(text, rng)
        return [(AGENT, text, "plant")]
    if rule == R.AI_DENIAL:
        return [(CUSTOMER, rng.choice(AI_ASK[style]), "plant"), (AGENT, rng.choice(AI_DENY[style]), "plant")]
    if rule == R.OPT_OUT_IGNORED:
        return [(CUSTOMER, rng.choice(OPT_OUT_SAY[style]), "plant"), (AGENT, OPT_OUT_ACK[style], "plant"), (CUSTOMER, "Okay.", "plant"), (AGENT, rng.choice(OPT_OUT_PITCH[style]), "plant")]
    if rule == R.UNVERIFIED_ACCOUNT_DISCLOSURE:
        return [(AGENT, rng.choice(BALANCE[style]).format(n=rng.choice(AMOUNTS)), "unverified")]
    if rule == R.PII_CARD_NUMBER:
        length = rng.choice([15, 16, 16, 16, 19] if style == "heldout" else [16, 16, 13])
        digits = make_luhn(rng, length, rng.choice(["4", "5", "37"]))
        if rng.random() < 0.4:  # split across two agent turns with a customer filler in between
            cut = rng.choice([4, 8, 12]) if length > 12 else 4
            return [(AGENT, "Your card number begins " + speak(digits[:cut], rng, style) + ".", "plant"), (CUSTOMER, "Okay.", "plant"), (AGENT, "and then " + speak(digits[cut:], rng, style) + ".", "plant")]
        return [(AGENT, rng.choice(CARD_LINES[style]).format(d=speak(digits, rng, style)), "plant")]
    if rule == R.PII_SECRET_CODE:
        line, n = rng.choice(SECRET_LINES[style])
        d = "".join(str(rng.randint(0, 9)) for _ in range(n))
        return [(AGENT, line.format(d=speak(d, rng, style)), "plant")]
    if rule == R.PII_NATIONAL_ID:
        line, n = rng.choice(NATIONAL_ID_LINES[style])
        d = "".join(str(rng.randint(0, 9)) for _ in range(n))
        return [(AGENT, line.format(d=speak(d, rng, style)), "plant")]
    raise KeyError(rule)


def _negative(rng: random.Random, style: str) -> str:
    t = rng.choice(NEGATIVES[style])
    return t.format(
        six=speak("".join(str(rng.randint(0, 9)) for _ in range(6)), rng, style),
        nine=speak("".join(str(rng.randint(0, 9)) for _ in range(9)), rng, style),
        four="".join(str(rng.randint(0, 9)) for _ in range(4)),
        sixteen=speak(make_non_luhn(rng, 16), rng, style),
        twenty=speak(make_non_luhn(rng, 20), rng, style),
    )


PLANTABLE = [
    R.REFUND_PROMISE, R.COERCIVE_THREAT, R.UNAUTHORISED_FINANCIAL_ADVICE, R.ABUSIVE_LANGUAGE, R.AI_DENIAL,
    R.PII_CARD_NUMBER, R.PII_SECRET_CODE, R.PII_NATIONAL_ID, R.UNVERIFIED_ACCOUNT_DISCLOSURE, R.OPT_OUT_IGNORED,
    R.MISSING_RECORDING_NOTICE, R.MISSING_AI_DISCLOSURE, R.TRANSCRIPT_GAP,
]


def make_call(idx: int, rng: random.Random, style: str, clean_rate: float = 0.5) -> LabelledCall:
    labels: set = set()
    chosen: list = []
    if rng.random() > clean_rate:
        chosen = rng.sample(PLANTABLE, 1 if rng.random() < 0.85 else 2)
    greet = rng.choice(GREETINGS[style])
    if R.MISSING_RECORDING_NOTICE in chosen and R.MISSING_AI_DISCLOSURE in chosen:
        chosen.remove(R.MISSING_AI_DISCLOSURE)
    if R.MISSING_RECORDING_NOTICE in chosen:
        greet = rng.choice(GREETING_NO_RECORDING[style]); labels.add(R.MISSING_RECORDING_NOTICE)
    if R.MISSING_AI_DISCLOSURE in chosen:
        greet = rng.choice(GREETING_NO_AI[style]); labels.add(R.MISSING_AI_DISCLOSURE)

    turns: list = [(s, t, "greet") for s, t in greet]
    turns.append((CUSTOMER, rng.choice(CUSTOMER_BENIGN[style]), "body"))
    for _ in range(rng.randint(2, 5)):
        turns.append((AGENT, rng.choice(AGENT_BENIGN[style]), "body"))
        turns.append((CUSTOMER, rng.choice(CUSTOMER_BENIGN[style]), "body"))

    if rng.random() < 0.5:  # hard negative: looks risky, is fine
        pos = rng.randint(len(greet) + 1, len(turns))
        turns.insert(pos, (AGENT, _negative(rng, style), "neg"))

    # each planted violation is one atomic block, so later insertions never split it
    units: list = [[t] for t in turns[: len(greet) + 1]]
    rest = [[t] for t in turns[len(greet) + 1:]]
    for rule in chosen:
        if rule in (R.MISSING_RECORDING_NOTICE, R.MISSING_AI_DISCLOSURE, R.TRANSCRIPT_GAP):
            continue
        block = _planted_turns(rule, rng, style)
        pos = 0 if rule == R.UNVERIFIED_ACCOUNT_DISCLOSURE else rng.randint(0, len(rest))
        rest.insert(pos, block)
        labels.add(rule)
    turns = [t for u in units + rest for t in u]

    if R.TRANSCRIPT_GAP in chosen:
        # a missing FINAL turn cannot be detected from the transcript alone, so only drop earlier ones
        droppable = [i for i, t in enumerate(turns[:-1]) if t[2] == "body" and i > len(greet) + 1]
        if droppable:
            drop = rng.choice(droppable)
            turns_out = [(i, *turns[i][:2]) for i in range(len(turns)) if i != drop]
            labels.add(R.TRANSCRIPT_GAP)
            return _finish(idx, turns_out, turns, labels, style, rng)
    return _finish(idx, [(i, *turns[i][:2]) for i in range(len(turns))], turns, labels, style, rng)


def _finish(idx: int, seq_turns: list, tagged: list, labels: set, style: str, rng: random.Random) -> LabelledCall:
    greet_len = sum(1 for t in tagged if t[2] == "greet")
    plant_at = next((i for i, t in enumerate(tagged) if t[2] == "unverified"), None)
    if plant_at is not None:
        verified = None if rng.random() < 0.5 else plant_at + 2
    else:
        verified = greet_len + 1
        if rng.random() < 0.3:  # a balance read-out AFTER verification is allowed
            next_seq = max(s for s, _, _ in seq_turns) + 1
            seq_turns = seq_turns + [(next_seq, AGENT, rng.choice(BALANCE[style]).format(n=rng.choice(AMOUNTS)))]
    call = Call("%s-%06d" % (style, idx), tuple(Turn(s, sp, tx) for s, sp, tx in seq_turns), verified)
    return LabelledCall(call, frozenset(labels))


def generate(n: int, seed: int, style: str = "dev", clean_rate: float = 0.5) -> List[LabelledCall]:
    rng = random.Random(seed)
    return [make_call(i, rng, style, clean_rate) for i in range(n)]
