from abc import ABC, abstractmethod
from typing import Any, Dict, List, Tuple

class ChatProvider(ABC):
    """Base interface for chat model providers."""
    @abstractmethod
    def create_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        response_format: Any = None
    ) -> Any:
        """Send a chat request and return the raw response."""
        pass

    @abstractmethod
    def parse_response(
        self,
        response: Any,
        include_tokens: bool
    ) -> Tuple[str, int, int]:
        """Return (message, prompt_tokens, completion_tokens) from the response."""
        pass


def parse_chat_response(response: Any, include_tokens: bool) -> Tuple[str, int, int]:
    """Parse OpenAI-style chat responses."""
    choice = response.choices[0].message
    message = getattr(choice, "parsed", choice.content)
    if not include_tokens:
        return message, None, None
    prompt_tokens = getattr(response.usage, "prompt_tokens", None)
    completion_tokens = getattr(response.usage, "completion_tokens", None)
    return message, prompt_tokens, completion_tokens


class EmbeddingProvider(ABC):
    """Base interface for embedding providers."""
    @abstractmethod
    def embed(self, texts: List[str]) -> List[List[float]]:
        """Convert a list of strings into embedding vectors."""
        pass
