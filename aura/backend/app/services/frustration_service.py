"""Frustration monitor: spots abusive, frustrated or impatient customers so a human can step in.

Each customer message earns points from several signals (English + Roman Urdu):
    abusive language / insults     strongest signal; one message is enough to alert
    negative sentiment             scaled by the sentiment model's intensity
    impatience cues                "hello??", "how many times", "jawab do", "still waiting"...
    repeating themselves           same message as one of their last few
    shouting                       ALL CAPS, "!!!", "???"
    asking for a human             "talk to a real person"
The conversation keeps a running level that decays on calm turns, so one grumpy word doesn't
page an admin but a conversation that keeps getting worse does.
"""
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field

CALM, ANNOYED, FRUSTRATED, ANGRY, ABUSIVE = "calm", "annoyed", "frustrated", "angry", "abusive"
SEVERITY = {CALM: 0, ANNOYED: 1, FRUSTRATED: 2, ANGRY: 3, ABUSIVE: 4}

DECAY = 0.6            # share of the previous level carried into the next turn
ALERT_LEVEL = 3.5      # running level that pages an admin (≈ two or three heated messages)

# Lookarounds instead of \b so masked words like "f***" and "sh*t" (which end in "*") still match.
_PROFANITY = re.compile(
    r"(?<![a-z])(f+u+c+k\w*|fck\w*|wtf|shit\w*|bitch\w*|bastard\w*|asshole\w*|dick\w*|"
    r"crap|damn you|go to hell|retard\w*|"
    r"[a-z][*#]{2,}[a-z]*|[a-z]{1,3}[*#]+[a-z]{1,4}|"                 # masked: f***, sh*t, a**hole
    r"bc|mc|bsdk|bhosd\w*|chutiy\w*|chutia|harami\w*|kamin[ae]\w*|kameen[ae]\w*|kutt[aei]\w*|"
    r"behen\s?chod|bhenchod|madar\s?chod|maa\s?chod|lanat|lanti|ullu ka pattha|tatti)(?![a-z])",
    re.IGNORECASE,
)
_INSULT = re.compile(
    r"\b(stupid|idiot\w*|dumb|moron\w*|useless|pathetic|loser|trash|garbage|scammers?|liars?|"
    r"shut up|worst|incompetent|clown\w*|joke of a|"
    r"bakwas|bekaar|bekar|faltu|ghatiya|bewakoof|pagal|gadh[ae]|jahil|nikamm[ae])\b",
    re.IGNORECASE,
)
_IMPATIENCE = re.compile(
    r"(hello\s*\?{2,}|anyone (there|here)|are you (even )?(there|listening)|reply( me)?\b|answer me|"
    r"still waiting|waiting for (so|too) long|how many times|i (already|just) (told|said|asked)|"
    r"not what i asked|you('re| are) not (listening|understanding|helping)|you don'?t understand|"
    r"waste of (my )?time|ridiculous|seriously\?|what the hell|for god'?s sake|come on|"
    r"hurry|asap|right now|immediately|"
    r"jawab do|jaldi karo|jaldi\b|kitni (dafa|baar|bar)|samajh nahi|samjh nahi|tang aa|"
    r"pagal kar|kab se|koi hai)",
    re.IGNORECASE,
)
_HUMAN = re.compile(
    r"\b(human|real person|real people|agent|representative|manager|supervisor|someone real|"
    r"insaan|banda|kisi (insaan|bande) se)\b",
    re.IGNORECASE,
)


@dataclass
class Assessment:
    level: float
    label: str
    reasons: list[str]
    abusive: bool
    wants_human: bool
    should_alert: bool        # page the admins now (first time, or the situation got worse)

    def as_payload(self) -> dict:
        return {"level": round(self.level, 2), "label": self.label, "reasons": self.reasons}


@dataclass
class _State:
    level: float = 0.0
    alerted_severity: int = -1
    recent: deque = field(default_factory=lambda: deque(maxlen=4))
    last_at: float = 0.0


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", text.lower()).strip()


def _shouting(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    caps = len(letters) >= 8 and sum(c.isupper() for c in letters) / len(letters) > 0.7
    return caps or bool(re.search(r"[!?]{3,}", text))


class FrustrationTracker:
    def __init__(self):
        self._states: dict[str, _State] = {}
        self._lock = threading.Lock()

    def assess(self, conversation_id: str, message: str, sentiment: str | None,
               intensity: float | None) -> Assessment:
        points, reasons = 0.0, []
        abusive = bool(_PROFANITY.search(message))
        insult = bool(_INSULT.search(message))
        if abusive:
            points += 3.0
            reasons.append("abusive language")
        elif insult:
            points += 2.0
            reasons.append("insulting language")
        if sentiment == "Negative":
            points += 1.5 * (intensity if intensity is not None else 0.6)
            if not reasons:
                reasons.append("negative sentiment")
        if _IMPATIENCE.search(message):
            points += 1.0
            reasons.append("impatient")
        if _shouting(message):
            points += 0.5
            reasons.append("shouting")
        wants_human = bool(_HUMAN.search(message))
        if wants_human:
            points += 1.0
            reasons.append("asked for a human")

        norm = _normalise(message)
        with self._lock:
            state = self._states.setdefault(conversation_id, _State())
            if norm and len(norm) > 3 and norm in state.recent:
                points += 1.5
                reasons.append("repeating themselves")
            state.recent.append(norm)
            state.level = state.level * DECAY + points
            if points == 0 and sentiment != "Negative":
                state.level *= 0.4      # a calm message ("ok thanks, how do refunds work?") cools things fast
            state.last_at = time.time()

            if abusive:
                label = ABUSIVE
            elif insult or state.level >= 4.5:      # "useless", "bakwas": angry, not profanity
                label = ANGRY
            elif state.level >= 2.5:
                label = FRUSTRATED
            elif state.level >= 1.2:
                label = ANNOYED
            else:
                label = CALM

            severity = SEVERITY[label]
            needs_human = abusive or insult or wants_human or state.level >= ALERT_LEVEL
            should_alert = needs_human and severity > state.alerted_severity
            if should_alert:
                state.alerted_severity = max(severity, SEVERITY[FRUSTRATED])
            level = state.level

        return Assessment(level, label, reasons, abusive, wants_human, should_alert)

    def reset(self, conversation_id: str):
        """Forget a conversation (customer left, or a human resolved it)."""
        with self._lock:
            self._states.pop(conversation_id, None)


_tracker: FrustrationTracker | None = None


def get_frustration_tracker() -> FrustrationTracker:
    global _tracker
    if _tracker is None:
        _tracker = FrustrationTracker()
    return _tracker
