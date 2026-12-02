"""Conservative intent routing before academic retrieval."""

import re
from dataclasses import dataclass
from typing import Literal

from app.schemas import ConversationMessage

QueryIntent = Literal["greeting", "system_help", "general_chat", "research", "follow_up"]
ResponseMode = Literal["research", "conversation", "help"]

_EDGE_PUNCTUATION = " \t\r\n.,!?;:。！？；：，、…'\"`()[]{}<>"
_RESEARCH_TERMS = re.compile(
    r"\b(?:e[\s-]?cargo|rbc|gmra|gra|role|roles|agent|agents|paper|papers|literature|"
    r"citation|citations|evidence|algorithm|algorithms|optimization|optimisation|"
    r"experiment|clinical|trial|trials|constraint|constraints|method|methods|model|models|"
    r"study|studies|framework|collaboration|formula|formulas|mathematical|application|applications)\b"
    r"|(?:研究|论文|文献|引用|证据|优化|实验|临床|试验|角色|代理|约束|应用|方法|模型|协作|公式)"
)

_SOCIAL_GROUPS: tuple[tuple[str, ...], ...] = (
    (
        "hi",
        "hello",
        "hey",
        "hi there",
        "hello there",
        "good morning",
        "good afternoon",
        "good evening",
        "你好",
        "您好",
        "嗨",
        "早上好",
        "下午好",
        "晚上好",
        "how are you",
        "how are you doing",
        "你好吗",
    ),
    (
        "thanks",
        "thank you",
        "thanks a lot",
        "thank you very much",
        "谢谢",
        "多谢",
        "非常感谢",
    ),
    ("bye", "goodbye", "see you", "see you later", "再见", "回头见"),
)

_HELP_PHRASES = {
    "help",
    "what can you do",
    "what do you do",
    "how can you help",
    "how do i use this",
    "how should i use this",
    "can you help me",
    "你能做什么",
    "你可以做什么",
    "你能帮我什么",
    "怎么使用你",
    "如何使用你",
    "帮助",
    "功能介绍",
}

_FOLLOW_UP_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"(?:can you )?explain (?:that|this|it) again",
        r"what does (?:that|this|it) mean",
        r"(?:can you )?explain (?:that|this|it) more simply",
        r"can you compare (?:those|these|the previous) methods",
        r"give (?:me )?an example",
        r"(?:再)?解释(?:一下|一遍)",
        r"(?:这|那|它)是什么意思",
        r"(?:能)?再简单(?:解释|说)(?:一下)?",
        r"举个例子",
        r"举一个例子",
        r"比较(?:一下)?(?:这些|那些|前面提到的)?方法",
    )
)

_GENERAL_GENERATION_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"(?:please )?tell me (?:a|one) (?:short )?joke(?: about [^?!.]{1,80})?(?: please)?",
        r"(?:please )?write (?:me )?(?:a )?(?:short )?(?:poem|story)"
        r"(?: about [^?!.]{1,80})?(?: please)?",
        r"(?:讲个|讲一个|说个|说一个)(?:简短的)?笑话(?:关于.{1,40})?",
        r"(?:写首|写一首)(?:简短的)?诗(?:关于.{1,40})?",
        r"(?:编个|编一个)(?:简短的)?故事(?:关于.{1,40})?",
    )
)


@dataclass(frozen=True)
class IntentDecision:
    intent: QueryIntent
    response_mode: ResponseMode
    response_text: str | None = None
    retrieval_question: str | None = None
    allow_generation: bool = False


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold().strip()).strip(_EDGE_PUNCTUATION)


def _is_research_request(text: str) -> bool:
    return bool(_RESEARCH_TERMS.search(text))


def _is_general_generation(text: str) -> bool:
    return any(pattern.fullmatch(text) for pattern in _GENERAL_GENERATION_PATTERNS)


def _has_research_context(history: list[ConversationMessage]) -> bool:
    for message in reversed(history):
        if message.role != "user":
            continue
        previous = _normalize(message.content)
        if not previous or _is_general_generation(previous):
            continue
        if _is_research_request(previous):
            return True
        if previous in _HELP_PHRASES or any(previous in group for group in _SOCIAL_GROUPS):
            continue
    return False


def _history_research_questions(history: list[ConversationMessage]) -> list[str]:
    questions: list[str] = []
    for message in history:
        if message.role != "user":
            continue
        normalized = _normalize(message.content)
        if not normalized or _is_general_generation(normalized):
            continue
        if _is_research_request(normalized):
            questions.append(message.content.strip())
    return questions[-3:]


def _is_follow_up(text: str) -> bool:
    return any(pattern.fullmatch(text) for pattern in _FOLLOW_UP_PATTERNS)


def _social_response(text: str) -> str:
    chinese = any("\u4e00" <= character <= "\u9fff" for character in text)
    for index, group in enumerate(_SOCIAL_GROUPS):
        if text in group:
            if chinese:
                return (
                    "你好！你想了解哪方面的 E-CARGO 研究？"
                    if index == 0
                    else "不客气！需要查找 E-CARGO 相关论文时，随时问我。"
                    if index == 1
                    else "再见，祝你一切顺利！"
                )
            return (
                "Hello! What would you like to explore in E-CARGO research?"
                if index == 0
                else "You're welcome. Ask anytime if you need help with E-CARGO research."
                if index == 1
                else "Goodbye! Take care."
            )
    return "Hello! What would you like to explore in E-CARGO research?"


def _contextual_retrieval_question(question: str, history: list[ConversationMessage]) -> str:
    context_questions = _history_research_questions(history)
    if not context_questions or len(question) > 400:
        return question
    prefix = "Prior research context (not evidence): "
    suffix = f"\nFollow-up question: {question}"
    context_budget = max(0, 500 - len(prefix) - len(suffix))
    recent_questions = context_questions[-2:]
    per_question_budget = context_budget // len(recent_questions) if recent_questions else 0
    context = " | ".join(item[:per_question_budget] for item in recent_questions)
    return f"{prefix}{context}{suffix}"[:500]


def route_query(question: str, history: list[ConversationMessage] | None = None) -> IntentDecision:
    """Classify only explicit non-research patterns; all uncertainty falls through to RAG."""
    history = history or []
    normalized = _normalize(question)

    # Explicit creative requests can be answered as fiction, without making research claims.
    if _is_general_generation(normalized):
        return IntentDecision(
            intent="general_chat",
            response_mode="conversation",
            response_text=(
                "I’m focused on E-CARGO research. Ask me about E-CARGO, RBC, GRA, GMRA, "
                "or a paper in the indexed collection."
            ),
            allow_generation=True,
        )

    if _is_follow_up(normalized):
        if _has_research_context(history):
            return IntentDecision(
                intent="follow_up",
                response_mode="research",
                retrieval_question=_contextual_retrieval_question(question, history),
            )
        return IntentDecision(
            intent="research", response_mode="research", retrieval_question=question
        )

    # Academic terms take priority over greetings/help wording in compound questions.
    if _is_research_request(normalized):
        return IntentDecision(
            intent="research", response_mode="research", retrieval_question=question
        )

    if any(normalized in group for group in _SOCIAL_GROUPS):
        return IntentDecision(
            intent="greeting",
            response_mode="conversation",
            response_text=_social_response(normalized),
        )

    if normalized in _HELP_PHRASES:
        chinese = any("\u4e00" <= character <= "\u9fff" for character in normalized)
        return IntentDecision(
            intent="system_help",
            response_mode="help",
            response_text=(
                "我可以检索索引中有关 E-CARGO、RBC、GRA、GMRA 及其应用的论文，并提供可核查的引用。"
                if chinese
                else "I can search indexed papers on E-CARGO, RBC, GRA, GMRA, "
                "and their applications, then return evidence and verifiable citations."
            ),
        )

    if _is_research_request(normalized):
        return IntentDecision(
            intent="research", response_mode="research", retrieval_question=question
        )

    if normalized in {"how are you", "how are you doing", "你好吗"}:
        return IntentDecision(
            intent="greeting",
            response_mode="conversation",
            response_text=(
                "我很好，谢谢！你可以问我 E-CARGO 相关研究问题。"
                if "\u4e00" <= normalized[0] <= "\u9fff"
                else "I’m doing well, thanks! What would you like to explore in E-CARGO research?"
            ),
        )

    # A named-person/assistant question is unambiguous small talk, not an academic claim.
    if normalized in {"what is your name", "what's your name", "who are you"}:
        return IntentDecision(
            intent="general_chat",
            response_mode="conversation",
            response_text=(
                "I’m the E-CARGO Knowledge Agent, focused on literature-grounded research help."
            ),
        )

    # Unknown and factual-looking inputs remain research questions by default.
    return IntentDecision(intent="research", response_mode="research", retrieval_question=question)
