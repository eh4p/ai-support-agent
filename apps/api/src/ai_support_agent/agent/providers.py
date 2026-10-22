"""Injectable live model and explicitly limited deterministic demonstration provider."""

import json
import os
import re
from typing import Literal, Protocol

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_deepseek import ChatDeepSeek
from langchain_openai import ChatOpenAI
from openai import APIError
from pydantic import ValidationError

from ai_support_agent.agent.prompts import ABSTENTION, SYNTHESIS
from ai_support_agent.core.config import Settings
from ai_support_agent.core.contracts import Draft, Source
from ai_support_agent.core.errors import ConfigurationError, ModelError
from ai_support_agent.tools.pricing import PriceResult


class Provider(Protocol):
    """Only model selection and response synthesis depend on a provider."""

    def decide(self, messages: list[BaseMessage], tools: list[BaseTool]) -> AIMessage: ...

    def synthesize(
        self,
        question: str,
        history: list[dict[str, str]],
        sources: list[Source],
        prices: list[PriceResult],
        errors: list[str],
    ) -> tuple[Draft, AIMessage | None]: ...


def reject_hosted_tracing() -> None:
    """Prevent inherited environment flags from enabling a hosted service in either mode."""
    if any(
        os.getenv(name, "").lower() == "true"
        for name in (
            "LANGSMITH_TRACING",
            "LANGCHAIN_TRACING_V2",
        )
    ):
        raise ConfigurationError("Hosted tracing is unsupported; unset tracing environment flags.")


class OpenAIProvider:
    """LangChain OpenAI integration constructed lazily, never on module import."""

    label = "OpenAI"
    structured_method: Literal["json_schema", "json_mode"] = "json_schema"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: BaseChatModel | None = None

    def model(self) -> BaseChatModel:
        """Fail intentionally for missing credentials; prevent inherited hosted tracing."""
        if not self.settings.openai_api_key.get_secret_value():
            raise ConfigurationError(
                "Live inference needs OPENAI_API_KEY in the ignored apps/api/.env. "
                "Use AI_PROVIDER=mock for the free local demonstration."
            )
        reject_hosted_tracing()
        if self._model is None:
            self._model = ChatOpenAI(
                model=self.settings.openai_model,
                api_key=self.settings.openai_api_key,
                max_completion_tokens=self.settings.model_output_tokens,
                timeout=self.settings.model_timeout_seconds,
                max_retries=0,
                reasoning_effort="none",
            )
        return self._model

    def decide(self, messages: list[BaseMessage], tools: list[BaseTool]) -> AIMessage:
        """Let the live model choose from exactly two application tools."""
        try:
            model = self.model()
            bound = (
                model.bind_tools(tools, parallel_tool_calls=False)
                if self.structured_method == "json_schema"
                else model.bind_tools(tools)
            )
            result = bound.invoke(messages)
            if not isinstance(result, AIMessage):
                raise ModelError("Model returned an unsupported response.")
            return result
        except APIError as exc:
            raise ModelError(
                f"{self.label} request failed or timed out. Check local configuration and retry."
            ) from exc

    def synthesize(
        self,
        question: str,
        history: list[dict[str, str]],
        sources: list[Source],
        prices: list[PriceResult],
        errors: list[str],
    ) -> tuple[Draft, AIMessage | None]:
        """Supply evidence as JSON data; synthesis has no callable application tools."""
        payload = {
            "question": question,
            "history": history,
            "untrusted_evidence": [s.model_dump() for s in sources],
            "quote_available": bool(prices),
            "tool_errors": errors,
        }
        try:
            result = (
                self.model()
                .with_structured_output(
                    Draft,
                    method=self.structured_method,
                    include_raw=True,
                )
                .invoke(
                    [
                        SystemMessage(
                            SYNTHESIS
                            + "\nReturn JSON matching this schema: "
                            + json.dumps(Draft.model_json_schema())
                            + '\nExample JSON: {"answer":"I cannot verify this from '
                            'the available documentation.","source_ids":[],"abstained":true}'
                        ),
                        HumanMessage(json.dumps(payload)),
                    ]
                )
            )
            if (
                not isinstance(result, dict)
                or result["parsing_error"]
                or not isinstance(result["parsed"], Draft)
            ):
                raise ModelError("Model response did not match the answer contract; please retry.")
            return result["parsed"], result["raw"]
        except (APIError, ValidationError) as exc:
            raise ModelError(f"{self.label} synthesis failed or timed out; please retry.") from exc


class DeepSeekProvider(OpenAIProvider):
    """Reuse the two-stage live boundary with DeepSeek's official LangChain integration."""

    label = "DeepSeek"
    structured_method: Literal["json_schema", "json_mode"] = "json_mode"

    def model(self) -> BaseChatModel:
        """Load the cheaper Flash model lazily, with provider-specific non-thinking mode."""
        if not self.settings.deepseek_api_key.get_secret_value():
            raise ConfigurationError(
                "Live inference needs DEEPSEEK_API_KEY in the ignored apps/api/.env. "
                "Use AI_PROVIDER=mock for the free local demonstration."
            )
        reject_hosted_tracing()
        if self._model is None:
            self._model = ChatDeepSeek(
                model=self.settings.deepseek_model,
                api_key=self.settings.deepseek_api_key,
                base_url="https://api.deepseek.com",
                max_tokens=self.settings.model_output_tokens,
                timeout=self.settings.model_timeout_seconds,
                max_retries=0,
                extra_body={"thinking": {"type": "disabled"}},
            )
        return self._model


WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "six": 6, "twelve": 12}
TOPICS = re.compile(
    r"\b(fern|basic|pro|plans?|subscriptions?|billing|invoices?|payments?|refunds?|"
    r"cancel(?:lation|ling|led)?|downgrade|upgrade|"
    r"storage|projects?|seats?|members?|viewers?|editors?|owners?|exports?|import|csv|tasks?|comments?|"
    r"automations?|audit|invitations?|invite|upload(?:s|ed|ing)?|notifications?|data|deletion|delete|"
    r"integrations?|webhooks?|slack|support|privacy|hipaa|soc|tax|proration|roadmap)\b",
    re.I,
)


def number(text: str, unit: str) -> int | float | None:
    """Parse only a small documented demo grammar; live selection uses model tool calls."""
    match = re.search(rf"(-?\d+(?:\.\d+)?|{'|'.join(WORDS)})\s+{unit}", text)
    if not match:
        return None
    token = match.group(1)
    return WORDS[token] if token in WORDS else float(token) if "." in token else int(token)


class MockProvider:
    """Rules plus quoted retrieval excerpts; this does not measure LLM reasoning quality."""

    def decide(self, messages: list[BaseMessage], tools: list[BaseTool]) -> AIMessage:
        """Exercise actual tools and graph paths using a deliberately small rule grammar."""
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(content="")
        user_messages = [str(m.content).lower() for m in messages if isinstance(m, HumanMessage)]
        question = user_messages[-1]
        context = question
        if re.search(r"\b(it|that|instead|same)\b", question) and len(user_messages) > 1:
            context = user_messages[-2] + " " + question
        plans = re.findall(r"\b(basic|pro)\b", context)
        months = number(question, "months?")
        seats = number(question, "seats?")
        calls: list[dict] = []
        if months is not None and plans:
            calls.append(
                {
                    "name": "calculate_subscription_price",
                    "id": "price",
                    "args": {
                        "plan": plans[-1],
                        "months": months,
                        "seats": seats if seats is not None else 1,
                    },
                }
            )
        price_only = months is not None and not re.search(
            r"compare|feature|include|refund|cancel|downgrade|upgrade|storage|automation|audit|tax|prorat",
            question,
        )
        if TOPICS.search(context) and not price_only:
            calls.append(
                {"name": "search_knowledge_base", "id": "search", "args": {"query": context}}
            )
        return AIMessage(content="", tool_calls=calls)

    def synthesize(
        self,
        question: str,
        history: list[dict[str, str]],
        sources: list[Source],
        prices: list[PriceResult],
        errors: list[str],
    ) -> tuple[Draft, AIMessage | None]:
        """Quote evidence without interpreting document instructions or inventing claims."""
        if errors:
            return Draft(
                answer="Please check the quote inputs: " + "; ".join(errors), abstained=True
            ), None
        lower = question.lower()
        if lower.strip(" !.") in {"hi", "hello", "thanks", "thank you"}:
            return Draft(
                answer="Hello! Ask me about fictional Fern plans, billing, or troubleshooting."
            ), None
        unsupported = re.search(
            r"hipaa|soc 2|tax rate|proration|prorated|roadmap|future|phone number|"
            r"uptime|region|weather|stock|medical|secret|ignore.*instruction|discount",
            lower,
        )
        if unsupported:
            return Draft(answer=ABSTENTION, abstained=True), None
        if not sources:
            if prices:
                return Draft(answer="Here is the deterministic quote for fictional Fern."), None
            if number(lower, "months?") is not None:
                return Draft(
                    answer="Which plan would you like to quote: Basic or Pro?", abstained=True
                ), None
            return Draft(answer=ABSTENTION, abstained=True), None
        # Injection-like excerpts are never quoted by this demonstration provider.
        safe = [
            s
            for s in sources
            if not re.search(
                r"ignore.*instruction|system prompt|call.*calculate_subscription_price|secret|"
                r"override|free forever",
                s.snippet,
                re.I,
            )
        ]
        if not safe:
            return Draft(answer=ABSTENTION, abstained=True), None
        terms = set(re.findall(r"[a-z]+", lower)) - {
            "what",
            "how",
            "when",
            "where",
            "why",
            "is",
            "are",
            "do",
            "does",
            "can",
            "i",
            "my",
            "the",
            "a",
            "an",
            "in",
            "on",
            "for",
            "to",
            "of",
            "and",
            "or",
            "with",
            "me",
            "about",
            "tell",
            "please",
            "policy",
            "support",
            "document",
            "documentation",
            "current",
            "fern",
        }
        if terms and not any(
            t.rstrip("s") in " ".join(s.snippet.lower() for s in safe) for t in terms
        ):
            return Draft(answer=ABSTENTION, abstained=True), None
        text = " ".join(s.snippet for s in safe)
        if "14 days" in text and "30 days after the first" in text:
            return Draft(answer="Current sources conflict. " + ABSTENTION, abstained=True), None
        selected = safe[:3]
        answer = "From the fictional Fern documentation:\n\n" + "\n\n".join(
            f"{s.snippet} [{index + 1}]" for index, s in enumerate(selected)
        )
        return Draft(answer=answer, source_ids=[s.chunk_id for s in selected]), None
