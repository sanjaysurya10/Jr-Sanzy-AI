"""Prompt files (FR-LLM-8): app/llm/prompts/<name>.md with ${placeholder} variables.

Every file is read once at startup. Services pass a PromptInput (file name plus values) and
never contain prompt text of their own.
"""

from pathlib import Path
from string import Template

from app.llm.types import PromptInput

PROMPT_DIRECTORY = Path(__file__).parent / "prompts"


class PromptLibrary:
    def __init__(self, directory: Path = PROMPT_DIRECTORY) -> None:
        self._templates = {
            path.stem: Template(path.read_text(encoding="utf-8"))
            for path in sorted(directory.glob("*.md"))
        }

    @property
    def names(self) -> frozenset[str]:
        return frozenset(self._templates)

    def render(self, prompt: PromptInput) -> str:
        template = self._templates.get(prompt.template)
        if template is None:
            raise ValueError(f"unknown prompt template: {prompt.template}")
        try:
            return template.substitute(prompt.variables)
        except KeyError as exc:
            raise ValueError(f"prompt {prompt.template} is missing variable {exc}") from exc
