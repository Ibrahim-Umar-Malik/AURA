"""
AURA AI pipeline.

Flow: safety(in) → preprocess → [intent ∥ sentiment] → RAG retrieve → scope check →
      confidence gate (store questions only) → escalation → LLM generate → safety(out) → response
"""
import asyncio
import logging
import re
import time
from app.services.preprocessor import preprocess
from app.services.intent_classifier import IntentClassifier, IntentResult
from app.services.sentiment_analyzer import SentimentAnalyzer, SentimentResult
from app.services.safety_service import check_safety
from app.services.scope_service import (
    IN_SCOPE, OUT_OF_SCOPE, SMALL_TALK, STRONG_MATCH, classify_scope, is_roman_urdu,
)
from app.services.frustration_service import (
    ABUSIVE, ANNOYED, CALM, Assessment, get_frustration_tracker,
)
from app.config import settings

logger = logging.getLogger(__name__)
_SUPPORT = settings.SUPPORT_EMAIL

_HUMAN_REQUEST = re.compile(
    r"\b(human|agent|person|someone|somebody|representative|rep|manager|supervisor|staff|"
    r"operator|real people|call me|insaan|banda)\b",
    re.IGNORECASE,
)
# Unambiguous hand-off requests escalate even when the classifier picks another intent.
_EXPLICIT_HANDOFF = re.compile(
    r"\b(talk|speak|chat|connect|transfer|put)\b.{0,25}\b(human|agent|person|someone|"
    r"representative|manager|supervisor|real people)\b"
    # Roman Urdu: "insaan se baat karni hai", "kisi bande se baat karao", "agent se rabta"
    r"|\b(insaan|insan|bande?|agent|human|manager)\s+(se|say)\s+(baat|bat|rabta)\b",
    re.IGNORECASE,
)


def _alert_reason(mood: Assessment) -> str:
    """Short reason shown on the admin alert."""
    if mood.label == ABUSIVE:
        return "Abusive language"
    if "insulting language" in mood.reasons:
        return "Insulting language"
    if mood.wants_human and len(mood.reasons) == 1:
        return "Customer asked for a human"
    detail = ", ".join(r for r in mood.reasons if r != "negative sentiment")
    return f"Customer is {mood.label}" + (f" ({detail})" if detail else "")


def _handoff_message(admins_online: bool, roman_urdu: bool) -> str:
    """Hand-off reply that only promises a person when one can actually join."""
    if admins_online:
        if roman_urdu:
            return ("Main ne hamari support team ke aik specialist ko is chat mein bula liya hai, woh "
                    "thori der mein aap se baat karenge. Tab tak aap mujhe bata sakte hain ke kya hua.")
        return ("I've asked one of our support specialists to join this chat; they'll be with you "
                "shortly. While you wait, tell me what happened so they have the full picture.")
    if roman_urdu:
        return ("Hamari human team is waqt available nahi hai (woh Monday se Saturday, subah 9 se raat "
                "9 baje tak hoti hai). Main ne aap ki chat flag kar di hai taake woh aap se rabta karein, "
                f"aur aap {_SUPPORT} par email bhi kar sakte hain. Tab tak main aap ki madad karta hoon.")
    return ("Our support team isn't online right now (they're available Monday to Saturday, 9 AM to "
            f"9 PM). I've flagged your chat so they follow up, and you can also email {_SUPPORT}. "
            "In the meantime, tell me what's going on and I'll do my best to sort it out.")


class AURAPipeline:
    def __init__(self):
        self._intent_clf: IntentClassifier | None = None
        self._sentiment_clf: SentimentAnalyzer | None = None
        self._rag_retriever = None
        self._llm_service = None
        self._memory = None
        self._loaded = False

    def load_models(self) -> None:
        from app.services.intent_classifier import get_intent_classifier
        from app.services.sentiment_analyzer import get_sentiment_analyzer
        from app.services.rag_service import get_retriever
        from app.services.llm_service import get_llm_service
        from app.services.memory_service import get_memory

        self._intent_clf = get_intent_classifier()
        self._sentiment_clf = get_sentiment_analyzer()
        self._rag_retriever = get_retriever()
        self._llm_service = get_llm_service()
        self._memory = get_memory()
        self._loaded = True
        logger.info("AURA pipeline loaded.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    async def _parallel_analysis(self, text: str) -> tuple[IntentResult, SentimentResult]:
        """FR-C09: asyncio.gather for parallel intent + sentiment."""
        intent_task = self._intent_clf.classify_async(text)
        sentiment_task = self._sentiment_clf.analyze_async(text)
        return await asyncio.gather(intent_task, sentiment_task)

    def _generate_clarification(self, intent_result: IntentResult) -> str:
        """FR-C03: Confidence gate — build a clarifying question from top-2 candidates."""
        top_2 = sorted(intent_result.all_scores.items(), key=lambda x: x[1], reverse=True)[:2]
        if len(top_2) >= 2:
            opt_a = top_2[0][0].replace("_", " ")
            opt_b = top_2[1][0].replace("_", " ")
            return (
                f"I want to make sure I help you correctly. "
                f"Are you asking about {opt_a} or {opt_b}?"
            )
        return "Could you please clarify what you need help with?"

    def _check_flagging(self, intent_result: IntentResult, sentiment_result: SentimentResult) -> bool:
        """FR-C10: Flag if low confidence OR (negative sentiment + high intensity)."""
        low_conf = intent_result.confidence < settings.CONFIDENCE_THRESHOLD
        negative_intense = (
            sentiment_result.polarity == "Negative" and sentiment_result.intensity > 0.75
        )
        return low_conf or negative_intense

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------
    async def process(self, message: str, session_id: str, conversation_id: str,
                      admins_online: bool = False, store: dict | None = None) -> dict:
        """admins_online: a human could join right now (decides what AURA promises).
        store: {"customer_id", "cart_id"} for chats from the AURA Wear widget (customer_id only when the
        shopper is signed in); enables live order / stock / cart / return answers."""
        if not self._loaded:
            self.load_models()

        start_time = time.time()

        # 1. Safety gate on incoming message
        safety_in = check_safety(message)
        if not safety_in.passed:
            return {
                "type": "safety_block",
                "message": ("I can't help with that one, but I'm happy to help with your orders, "
                            "deliveries, returns or account."),
                "flagged": True,
                "response_time_ms": int((time.time() - start_time) * 1000),
            }

        # 2. Preprocess (FR-C01)
        clean_text = preprocess(message)
        if not clean_text:
            return {
                "type": "ai_response",
                "message": "I didn't quite catch that. Could you please rephrase?",
                "response_time_ms": int((time.time() - start_time) * 1000),
            }

        # 3. Parallel intent + sentiment (FR-C02, FR-C04)
        intent_result, sentiment_result = await self._parallel_analysis(clean_text)

        # 3b. Frustration monitor: abusive / frustrated / impatient customers page the admins
        mood = get_frustration_tracker().assess(
            conversation_id, message, sentiment_result.polarity, sentiment_result.intensity)
        roman_urdu = is_roman_urdu(message)
        extra = {"frustration": mood.as_payload(), "alert": _alert_reason(mood) if mood.should_alert else None}

        # 4. RAG retrieval (FR-C07) — previous customer message gives short follow-ups their topic
        previous_user = next(
            (h["content"] for h in reversed(self._memory.format_for_llm(session_id))
             if h["role"] == "user"),
            None,
        )
        try:
            chunks = await self._rag_retriever.retrieve_async(clean_text, previous_query=previous_user)
        except Exception as e:
            logger.warning(f"RAG retrieval failed: {e}")
            chunks = []

        # 5. Scope: is this about the store at all? Off-topic messages and small talk get no
        #    passages (they'd drag the reply toward order tracking) and skip the clarification gate.
        scope = classify_scope(message, max((c.score for c in chunks), default=0.0))

        # 5b. Live store data (orders, stock, cart, returns) for AURA Wear chats
        store_ctx = None
        if store is not None:
            from app.services import store_tools
            store_ctx = await store_tools.gather(message, store.get("customer_id"), store.get("cart_id"))
            if store_ctx:
                scope = IN_SCOPE
        if scope in (OUT_OF_SCOPE, SMALL_TALK):
            chunks = []

        # 6. Confidence gate (FR-C03) — only for store questions; a clarifying "billing or
        #    complaint?" question makes no sense for "who won the match?"
        if (scope == IN_SCOPE
                and not store_ctx                     # we already know what they're asking about
                # a strong knowledge-base match means the question is clear even if the zero-shot
                # intent model is unsure which label fits ("How can I track my order?")
                and max((c.score for c in chunks), default=0.0) < STRONG_MATCH
                and intent_result.confidence < settings.CONFIDENCE_THRESHOLD
                and mood.label in (CALM, ANNOYED)     # an upset customer needs help, not a quiz
                and not _EXPLICIT_HANDOFF.search(message)):
            clarification = self._generate_clarification(intent_result)
            self._memory.add(session_id, "user", message)
            self._memory.add(session_id, "assistant", clarification)
            return {
                "type": "clarification",
                "message": clarification,
                "intent": intent_result.label,
                "sentiment": sentiment_result.polarity,
                "confidence": round(intent_result.confidence, 4),
                "scope": scope,
                "flagged": False,
                "response_time_ms": int((time.time() - start_time) * 1000),
                **extra,
            }

        # 7. Auto-escalate on explicit escalation intent. The zero-shot classifier also tags plain
        #    questions as escalation (e.g. "Can I pay in instalments?" scores higher than "talk to
        #    a human"), so the message must actually ask for a person.
        if _EXPLICIT_HANDOFF.search(message) or (
                intent_result.label in ("escalation_request", "escalation")
                and _HUMAN_REQUEST.search(message)):
            escalation_msg = _handoff_message(admins_online, roman_urdu)
            if not extra["alert"]:
                extra["alert"] = "Customer asked for a human"
            self._memory.add(session_id, "user", message)
            self._memory.add(session_id, "assistant", escalation_msg)
            return {
                "type": "escalation",
                "message": escalation_msg,
                "intent": intent_result.label,
                "sentiment": sentiment_result.polarity,
                "confidence": round(intent_result.confidence, 4),
                "scope": scope,
                "flagged": True,
                "response_time_ms": int((time.time() - start_time) * 1000),
                **extra,
            }

        # 8. Update memory with current user turn (FR-C09)
        self._memory.add(session_id, "user", message)
        history = self._memory.format_for_llm(session_id)

        # 9. LLM generation (FR-C08)
        llm_result = await self._llm_service.generate_async(
            message=clean_text,
            intent=intent_result.label,
            sentiment=sentiment_result.polarity,
            history=history,
            chunks=chunks,
            scope=scope,
            frustration=mood.label,
            human_available=admins_online,
            # impatient or repeating themselves: restating an earlier answer only makes it worse.
            # (Not merely upset: on a first angry message there is no earlier answer to avoid.)
            stuck=any(r in mood.reasons for r in ("impatient", "repeating themselves")),
            store_data=store_ctx.as_prompt() if store_ctx else "",
            store_reply=store_ctx.reply if store_ctx else None,
        )

        # 10. Safety gate on LLM output
        safety_out = check_safety(llm_result.text, direction="output")
        if not safety_out.passed:
            llm_result.text = (
                "I'm sorry, I cannot provide a response to that. "
                "Please contact our support team directly."
            )

        # 11. Store assistant response in memory
        self._memory.add(session_id, "assistant", llm_result.text)

        # 12. Flagging (FR-C10)
        should_flag = self._check_flagging(intent_result, sentiment_result) or mood.should_alert

        return {
            "type": "ai_response",
            "message": llm_result.text,
            "intent": intent_result.label,
            "sentiment": sentiment_result.polarity,
            "confidence": round(intent_result.confidence, 4),
            "intensity": round(sentiment_result.intensity, 4),
            "scope": scope,
            "flagged": should_flag,
            # Weak matches are passed to the LLM but not shown as sources: for "weather in
            # Lahore" the shipping doc is retrieved, yet it isn't what the answer is based on.
            # (and not for the fallback's apology to an upset customer, which uses no KB passage)
            "sources": llm_result.sources if scope == IN_SCOPE and not (
                llm_result.simulated and mood.label not in (CALM, ANNOYED)) else [],
            "response_time_ms": int((time.time() - start_time) * 1000),
            "simulated": llm_result.simulated,
            "cards": store_ctx.cards if store_ctx else [],
            "actions": store_ctx.actions if store_ctx else [],
            "tools": store_ctx.tools if store_ctx else [],
            **extra,
        }
