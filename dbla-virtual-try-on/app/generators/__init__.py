"""The generator is a slot, not a dependency.

Gemini is the engine because it is the only one tested that respects the lace: FLUX.2
gave better skin and redrew the gown into a generic pattern, which fails the first
rule. But the field moves, and the shop should be able to change engine without
changing anything else, so everything upstream speaks to this protocol and nothing
upstream knows which adapter is behind it.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GenResult:
    image: Path | None
    cost_usd: float = 0.0
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.image is not None


@runtime_checkable
class Generator(Protocol):
    name: str

    def generate(self, prompt: str, references: list[Path], out: Path) -> GenResult:
        """Never raises for an expected failure. Quota, no key, a refusal: all come
        back as a GenResult with an error, because a batch that dies on the first
        quota message has lost the rest of the queue for no reason."""

    async def health_check(self) -> bool:
        """Optional: verifica si el adaptador está disponible (login, red, selectores)."""
        return True


class AdapterFactory:
    """Crea adaptadores con health check y fallback automático usando Settings."""

    def __init__(self, staging: Path, settings):
        self.staging = staging
        self.settings = settings
        self._adapters = {}

    def _create_adapter(self, name: str):
        """Instancia perezosa del adaptador."""
        if name == "manual":
            from app.generators.manual import ManualGenerator
            return ManualGenerator(self.staging)
        elif name == "chatgpt_web":
            from app.generators.chatgpt_web import ChatGPTWebGenerator
            return ChatGPTWebGenerator(self.staging)
        elif name == "gemini_web":
            from app.generators.gemini_web import GeminiWebGenerator
            return GeminiWebGenerator(self.staging)
        elif name == "chrome":
            from app.generators.chrome import ChromeGenerator
            return ChromeGenerator()
        elif name == "gemini":
            from app.generators.gemini import GeminiGenerator
            return GeminiGenerator()
        elif name == "openai":
            from app.generators.openai_images import OpenAIImageGenerator
            return OpenAIImageGenerator()
        raise ValueError(f"Unknown generator: {name}")

    def _fallback_chain(self, name: str):
        """Devuelve la cadena de fallback para un generador desde settings."""
        name = name.lower().strip()
        return self.settings.generator_fallback_order.get(name, ["manual"])

    async def create(self, name: str):
        """Crea adaptador, hace health check, y cae a fallback si falla."""
        name = name.lower().strip()
        if name not in self.settings.generator_fallback_order:
            log.warning(f"Generator '{name}' desconocido, usando 'manual'")
            name = "manual"

        # Intentar adaptador principal
        adapter = self._create_adapter(name)
        if hasattr(adapter, "health_check"):
            try:
                healthy = await adapter.health_check()
                if healthy:
                    log.info(f"Generador '{name}' saludable")
                    return adapter
                log.warning(f"Generador '{name}' no saludable (health_check=False)")
            except Exception as e:
                log.warning(f"Generador '{name}' health_check falló: {e}")

        # Fallback chain desde settings
        for fallback in self._fallback_chain(name):
            log.info(f"Probando fallback: {fallback}")
            fb = self._create_adapter(fallback)
            if hasattr(fb, "health_check"):
                try:
                    if await fb.health_check():
                        log.info(f"Usando fallback: {fallback}")
                        return fb
                except Exception as e:
                    log.warning(f"Fallback '{fallback}' health_check falló: {e}")
            else:
                # Sin health_check, asumir que funciona
                log.info(f"Usando fallback (sin health_check): {fallback}")
                return fb

        # Último recurso: manual
        log.warning("Todos los fallbacks fallaron, usando 'manual'")
        return self._create_adapter("manual")

    def create_sync(self, name: str):
        """Versión síncrona para compatibilidad (sin health_check)."""
        name = name.lower().strip()
        if name not in self.settings.generator_fallback_order:
            name = "manual"
        return self._create_adapter(name)
