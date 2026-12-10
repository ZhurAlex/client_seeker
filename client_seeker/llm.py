from langchain.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

MAX_RETRIES = 2


class LLMClient:
    """Structured-output LLM calls with a Gemini → OpenAI fallback chain.

    Base models are created once; the response schema is attached per call,
    because it differs between tasks (profile, posting facts, draft).
    Callers receive the client as a dependency, so tests can pass a fake
    object with the same `request` method instead of patching this module.
    """

    def __init__(
        self,
        gemini_model: str = "gemini-3.8-flash",
        openai_model: str = "gpt-5-mini",
        max_retries: int = MAX_RETRIES,
    ):
        self._gemini = ChatGoogleGenerativeAI(model=gemini_model, max_retries=max_retries)
        self._openai = ChatOpenAI(model=openai_model, max_retries=max_retries)

    def request[T: BaseModel](
        self,
        message: str | list[dict],
        system_prompt: str,
        response_model: type[T],
    ) -> T:
        """Send a message and get an instance of `response_model` back.

        `message` is plain text, or a list of content blocks
        (e.g. text + a PDF `file` block for the resume).
        """
        primary = self._gemini.with_structured_output(response_model)
        fallback = self._openai.with_structured_output(response_model)
        chain = primary.with_fallbacks([fallback])
        return chain.invoke([SystemMessage(system_prompt), HumanMessage(message)])
