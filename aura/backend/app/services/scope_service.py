"""Decide whether a customer message is about the store before answering it.

Retrieval similarity alone can't separate the two: "who is the prime minister of pakistan"
scores 0.42 against the KB while "Return kaise karun?" scores 0.27. So scope combines
retrieval strength with store vocabulary (English + Roman Urdu) and a small-talk check.

    in_scope      clearly about the store → answer from the KB
    uncertain     weak match, no store words → the LLM decides, passages marked as unreliable
    out_of_scope  nothing relevant at all → decline warmly, no passages
    small_talk    greetings / thanks / goodbyes → reply in kind
"""
import re

IN_SCOPE, UNCERTAIN, OUT_OF_SCOPE, SMALL_TALK = "in_scope", "uncertain", "out_of_scope", "small_talk"

STRONG_MATCH = 0.50   # top KB similarity that counts as on-topic by itself (calibrated on evaluation/)

_STORE_WORDS = re.compile(
    r"\b(orders?|deliver\w*|ship\w*|courier|parcel|package|track\w*|dispatch\w*|rider|"
    r"returns?|returning|refund\w*|exchange|cancel\w*|replace\w*|"
    r"pay|paid|payment\w*|charge[ds]?|card|cod|cash on delivery|instal+ments?|bnpl|wallet|"
    r"invoice|receipt|bill\w*|price\w*|discount\w*|promo\w*|voucher\w*|coupon\w*|sale|points|"
    r"premium|membership|subscription|account|log ?in|sign ?up|password|otp|profile|"
    r"products?|items?|size|stock|warranty|install\w*|authentic|fake|original|"
    r"damaged|broken|defective|missing|wrong item|complain\w*|agent|human|support|"
    r"store|shop\w*|buy|bought|purchase\w*|seller|box|company|service|staff|scam|fraud|"
    r"gift\w*|wrap\w*|app|website|site|checkout|cart|crash\w*|error|bug|notifications?|address|"
    r"qist\w*|kist\w*|express|escalat\w*|"
    r"wapis|wapas|paise|paisay|raqam|saman|samaan|parcel)\b",
    re.IGNORECASE,
)

_SMALL_TALK_WORD = (
    r"(hi+|hey+|hel+o+w*|hiya|yo|salam|salaam|as+alam\s*[ou]?\s*[ae]?la[iy]kum|salam\s*[ae]?la[iy]kum|"
    r"wa?\s*la[iy]kum\s*as+alam|aoa|good (morning|afternoon|"
    r"evening|night)|how are you( doing)?|how r u|what'?s up|sup|thanks?( you)?|thank u|thx|ty|"
    r"shukriya|ok(ay)?|cool|great|nice|awesome|bye|goodbye|see you|take care|allah hafiz|"
    r"khuda hafiz|aura|there|bro|man|yaar|again|so much|a lot)"
)
# One or more small-talk words and nothing else: "hi", "ok bye", "thanks a lot aura!"
_SMALL_TALK = re.compile(rf"^\s*({_SMALL_TALK_WORD}[\s!.,?]*)+$", re.IGNORECASE)


ROMAN_URDU_STRONG_MATCH = 0.65


def classify_scope(message: str, top_similarity: float) -> str:
    if _SMALL_TALK.match(message):
        return SMALL_TALK
    if _STORE_WORDS.search(message):
        return IN_SCOPE
    if is_roman_urdu(message):
        # Any Roman Urdu text sits close to the Roman Urdu FAQ in embedding space ("aam ka kia rate
        # hy" scores 0.50, "petrol ki qeemat" 0.55), so similarity alone can't vouch for it.
        return IN_SCOPE if top_similarity >= ROMAN_URDU_STRONG_MATCH else OUT_OF_SCOPE
    if top_similarity >= STRONG_MATCH:
        return IN_SCOPE
    if top_similarity > 0:
        return UNCERTAIN
    return OUT_OF_SCOPE


# Roman Urdu (Urdu typed in Latin letters), counting distinct marker words. Includes the common
# chat spellings ("kia", "hy", "krna", "mjhe"); ambiguous English words (to, he, me, so) are left out.
_ROMAN_URDU = re.compile(
    r"\b(hai|hain|hy|hn|ha|kya|kia|kiya|kaise|kaisa|kaisi|kese|kesa|kaisay|kab|kahan|kidhar|kyun|"
    r"kyon|kitna|kitni|kitne|mera|meri|mere|mujhe|mujhay|mjhe|mjhy|aap|ap|apka|apki|apna|apni|"
    r"nahi|nahin|nai|nhi|karun|krun|karna|krna|karo|kro|kar|raha|rahi|rha|rhi|tha|thi|aaj|kal|"
    r"abhi|bhai|yaar|yar|theek|thik|acha|accha|chahiye|chahie|chahta|chahti|batao|btao|bataein|"
    r"wapis|wapas|paise|paisay|aayega|ayega|aaega|mila|milega|milay|ka|ki|ke|ko|se|wala|wali|"
    r"gaya|gya|hua|hoa|hun|hoon|bhi|lekin|magar|jaldi|kuch|sab|kab tak)\b",
    re.IGNORECASE,
)


def is_roman_urdu(message: str) -> bool:
    return len({w.lower() for w in _ROMAN_URDU.findall(message)}) >= 2
