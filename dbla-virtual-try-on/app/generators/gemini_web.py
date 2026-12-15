"""Gemini web engine: same staging folder as ChatGPT, marked with site.txt for the extension."""
from pathlib import Path

from app.generators import GenResult
from app.generators.chatgpt_web import GEMINI_URL, ChatGPTWebGenerator  # noqa: F401


class GeminiWebGenerator(ChatGPTWebGenerator):
    name = "gemini_web"

    def generate(self, prompt: str, references: list[Path], out: Path) -> GenResult:
        result = super().generate(prompt, references, out)
        if result.error:
            return GenResult(None, error="No se pudieron preparar las referencias para Gemini. / Could not prepare the references for Gemini.")
        try:
            (self.staging / "site.txt").write_text("gemini", encoding="utf-8")
        except OSError:
            return GenResult(None, error="No se pudo marcar la carpeta para Gemini. / Could not mark the folder for Gemini.")
        return result
