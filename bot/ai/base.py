from abc import ABC, abstractmethod

class AIProvider(ABC):
    @abstractmethod
    async def generate(self, prompt: str, *, timeout: int = 15) -> str:
        """Generate text given a prompt. Should raise exceptions on fatal error."""
        raise NotImplementedError
