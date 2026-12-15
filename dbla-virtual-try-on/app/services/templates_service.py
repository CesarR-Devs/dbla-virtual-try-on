"""Plantillas de prompt por tipo de vestido.

Permite prellenar la hoja de bloqueo con valores iniciales adecuados a cada
tipo de vestido de novia (sirena, princesa, corte A, etc.) para que el
operador solo tenga que revisar y ajustar, no escribir desde cero.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.locksheet import LockSheet
from app.settings import Settings
from app.store import Store


@dataclass(frozen=True)
class DressTemplate:
    """Una plantilla de vestido."""
    id: str
    name: str
    description: str
    silhouette: str
    neckline: str
    straps: str
    lace: str
    train: str
    finish: str
    colour_hex: str
    key_features: list[str]
    unknowns: list[str]


# Plantillas disponibles
TEMPLATES: dict[str, DressTemplate] = {
    "mermaid": DressTemplate(
        id="mermaid",
        name="Sirena",
        description="Ajustado hasta las rodillas, luego se abre en cola.",
        silhouette="sirena",
        neckline="escote palabra de honor",
        straps="sin tirantes",
        lace="encaje en el corpiño",
        train="cola corta",
        finish="tela satinada",
        colour_hex="#FFFFFF",
        key_features=["corte ajustado", "encaje corpiño", "cola mínima"],
        unknowns=["detalles de espalda"],
    ),
    "princess": DressTemplate(
        id="princess",
        name="Princesa",
        description="Corpiño ajustado y falda muy abullonada.",
        silhouette="princesa",
        neckline="escote corazón",
        straps="tirantes finos",
        lace="encaje en corpiño y cinturón",
        train="cola media",
        finish="tul y raso",
        colour_hex="#FFFFFF",
        key_features=["falda abullonada", "cinturón encaje", "escote corazón"],
        unknowns=["volumen de falda"],
    ),
    "a_line": DressTemplate(
        id="a_line",
        name="Corte A",
        description="Silueta en A, clásica y versátil.",
        silhouette="corte A",
        neckline="escote redondo",
        straps="manga corta",
        lace="encaje en mangas",
        train="cola corta",
        finish="encaje y tul",
        colour_hex="#FFFFFF",
        key_features=["silueta A", "manga corta", "encaje"],
        unknowns=["longitud de manga"],
    ),
    "ball_gown": DressTemplate(
        id="ball_gown",
        name="Vestido de baile",
        description="Falda muy voluminosa, estilo baile de graduación.",
        silhouette="voluminoso",
        neckline="escote barco",
        straps="sin mangas",
        lace="encaje en el corpiño",
        train="cola larga",
        finish="organza y raso",
        colour_hex="#FFFFFF",
        key_features=["falda muy voluminosa", "cola larga", "corpiño ajustado"],
        unknowns=["estructura de la falda"],
    ),
    "sheath": DressTemplate(
        id="sheath",
        name="Recto / Tubo",
        description="Corte recto, ceñido al cuerpo.",
        silhouette="recto",
        neckline="escote en V",
        straps="manga tres cuartos",
        lace="encaje en el escote",
        train="sin cola",
        finish="crepé y encaje",
        colour_hex="#FFFFFF",
        key_features=["corte recto", "escote en V", "sin cola"],
        unknowns=["longitud total"],
    ),
    "two_piece": DressTemplate(
        id="two_piece",
        name="Dos piezas",
        description="Top y falda separados.",
        silhouette="dos piezas",
        neckline="escote cuadrado",
        straps="tirantes anchos",
        lace="encaje en el top",
        train="cola media",
        finish="raso y encaje",
        colour_hex="#FFFFFF",
        key_features=["top y falda separados", "tirantes anchos", "encaje top"],
        unknowns=["tipo de cintura"],
    ),
}


def list_templates() -> list[dict]:
    """Devuelve todas las plantillas disponibles como diccionarios."""
    return [
        {
            "id": t.id,
            "name": t.name,
            "description": t.description,
            "silhouette": t.silhouette,
            "neckline": t.neckline,
            "straps": t.straps,
            "lace": t.lace,
            "train": t.train,
            "finish": t.finish,
            "colour_hex": t.colour_hex,
            "key_features": t.key_features,
            "unknowns": t.unknowns,
        }
        for t in TEMPLATES.values()
    ]


def get_template(template_id: str) -> DressTemplate | None:
    """Devuelve una plantilla por su ID, o None si no existe."""
    return TEMPLATES.get(template_id)


def apply_template(template_id: str, sku: str, references: list[str]) -> LockSheet | None:
    """Crea una hoja de bloqueo a partir de una plantilla."""
    template = get_template(template_id)
    if template is None:
        return None

    # El primer ángulo de referencia es el principal
    view = references[0].rsplit("/", 1)[-1] if references else "front"

    return LockSheet(
        sku=sku,
        view=view,
        silhouette=template.silhouette,
        neckline=template.neckline,
        straps=template.straps,
        lace=template.lace,
        train=template.train,
        finish=template.finish,
        colour_hex=template.colour_hex,
        key_features=list(template.key_features),
        unknowns=list(template.unknowns),
        written_at="",
        written_from=[r.rsplit("/", 1)[-1] for r in references],
    )


class TemplatesService:
    """Servicio de plantillas de vestido."""

    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store

    def list_templates(self) -> list[dict]:
        """Devuelve todas las plantillas disponibles."""
        return list_templates()

    def apply_template(self, template_id: str, key: str, references: list[str]) -> LockSheet | None:
        """Aplica una plantilla a un trabajo (crea hoja de bloqueo)."""
        from app.store import Store
        sku = key.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        return apply_template(template_id, sku, references)