"""Medición de calidad automática para resultados de generación.

Combina mediciones estructurales (SSIM, bordes, textura) en una puntuación de
confianza 0-100 y marca cuando una revisión humana es obligatoria.
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from app.checks.artifacts import watermark_ghost
from app.checks.skin import measure as skin_measure
from app.settings import Settings
from app.store import State, Store


class QualityService:
    """Calcula puntuación de confianza y detecta defectos automáticos."""

    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store

    # Umbrales calibrados
    SSIM_EXCELLENT = 0.92      # por encima, muy similar al original
    SSIM_GOOD = 0.85           # por encima, cambio aceptable
    SSIM_POOR = 0.70           # por debajo, cambio drástico
    EDGE_EDGE_RATIO = 0.15     # fracción de bordes anormales que dispara alerta
    CONFIDENCE_AUTO_APPROVE = 85  # por encima, no requiere revisión obligatoria
    CONFIDENCE_MANDATORY_REVIEW = 60  # por debajo, revisión humana obligatoria

    def score(self, original_path: Path | str, result_path: Path | str) -> dict:
        """Devuelve puntuación de confianza y lista de defectos detectados."""
        result: dict = {
            "confidence": 0,
            "defects": [],
            "metrics": {},
            "mandatory_review": False,
            "review_reasons": [],
        }

        orig = cv2.imread(str(original_path))
        res = cv2.imread(str(result_path))

        if orig is None or res is None:
            result["confidence"] = 0
            result["defects"].append("No se pudieron leer una o ambas imágenes.")
            result["mandatory_review"] = True
            result["review_reasons"].append("Imagen no legible")
            return result

        # 1. SSIM - similitud estructural
        ssim_val = self._ssim(orig, res)
        result["metrics"]["ssim"] = round(ssim_val, 3)

        # 2. Detección de bordes anormales (candy-wrapper)
        edge_ratio = self._edge_anomaly_ratio(orig, res)
        result["metrics"]["edge_anomaly_ratio"] = round(edge_ratio, 3)

        # 3. Marca de agua fantasma (watermark ghost)
        ghost = watermark_ghost(result_path)
        result["metrics"]["watermark_ghost"] = ghost if ghost is not None else 0.0

        # 4. Textura de piel (si hay rostro detectable)
        skin = skin_measure(result_path)
        result["metrics"]["skin_texture"] = skin.value if skin.value is not None else None

        # Calcular confianza (0-100)
        confidence = self._compute_confidence(ssim_val, edge_ratio, ghost, skin)
        result["confidence"] = confidence

        # Defectos y revisión obligatoria
        if edge_ratio > self.EDGE_EDGE_RATIO:
            result["defects"].append("Bordes anormales detectados (posible candy-wrapper o inventado)")
            result["review_reasons"].append("bordes anormales")
            result["mandatory_review"] = True

        if ghost is not None and ghost > 2.0:
            result["defects"].append("Posible marca de agua fantasma (halo estructural)")
            result["review_reasons"].append("marca de agua")
            result["mandatory_review"] = True

        if skin.value is not None and skin.anchored_on == "given" and skin.verdict == "too smooth":
            result["defects"].append("Piel demasiado lisa (posible render, no fotografía)")
            result["review_reasons"].append("piel sintética")
            result["mandatory_review"] = True

        if ssim_val < self.SSIM_POOR:
            result["defects"].append("Cambio drástico respecto al original (SSIM bajo)")
            result["review_reasons"].append("cambio drástico")
            result["mandatory_review"] = True

        # Confianza baja siempre dispara revisión
        if confidence < self.CONFIDENCE_MANDATORY_REVIEW:
            result["mandatory_review"] = True
            result["review_reasons"].append("confianza baja")

        # Si no hay defectos y confianza alta, no es obligatorio
        if not result["mandatory_review"] and confidence >= self.CONFIDENCE_AUTO_APPROVE:
            result["mandatory_review"] = False

        return result

    def _ssim(self, img1: np.ndarray, img2: np.ndarray) -> float:
        """SSIM simplificado entre dos imágenes."""
        # Normalizar tamaño
        h, w = min(img1.shape[0], img2.shape[0]), min(img1.shape[1], img2.shape[1])
        i1 = cv2.resize(img1, (w, h), interpolation=cv2.INTER_AREA)
        i2 = cv2.resize(img2, (w, h), interpolation=cv2.INTER_AREA)

        g1 = cv2.cvtColor(i1, cv2.COLOR_BGR2GRAY).astype(np.float64)
        g2 = cv2.cvtColor(i2, cv2.COLOR_BGR2GRAY).astype(np.float64)

        # Constantes de SSIM
        c1 = (0.01 * 255) ** 2
        c2 = (0.03 * 255) ** 2

        mu1 = cv2.GaussianBlur(g1, (11, 11), 1.5)
        mu2 = cv2.GaussianBlur(g2, (11, 11), 1.5)

        mu1_sq = mu1 ** 2
        mu2_sq = mu2 ** 2
        mu1_mu2 = mu1 * mu2

        sigma1_sq = cv2.GaussianBlur(g1 ** 2, (11, 11), 1.5) - mu1_sq
        sigma2_sq = cv2.GaussianBlur(g2 ** 2, (11, 11), 1.5) - mu2_sq
        sigma12 = cv2.GaussianBlur(g1 * g2, (11, 11), 1.5) - mu1_mu2

        ssim_map = ((2 * mu1_mu2 + c1) * (2 * sigma12 + c2)) / \
            ((mu1_sq + mu2_sq + c1) * (sigma1_sq + sigma2_sq + c2))

        return float(ssim_map.mean())

    def _edge_anomaly_ratio(self, orig: np.ndarray, res: np.ndarray) -> float:
        """Ratio de bordes en el resultado que no existen en el original."""
        h, w = min(orig.shape[0], res.shape[0]), min(orig.shape[1], res.shape[1])
        o1 = cv2.resize(orig, (w, h), interpolation=cv2.INTER_AREA)
        o2 = cv2.resize(res, (w, h), interpolation=cv2.INTER_AREA)

        g1 = cv2.cvtColor(o1, cv2.COLOR_BGR2GRAY)
        g2 = cv2.cvtColor(o2, cv2.COLOR_BGR2GRAY)

        e1 = cv2.Canny(g1, 50, 150)
        e2 = cv2.Canny(g2, 50, 150)

        # Bordes en resultado que no están en original (dilatar e1 para tolerancia)
        kernel = np.ones((3, 3), np.uint8)
        e1_dilated = cv2.dilate(e1, kernel, iterations=1)

        # Nuevos bordes = e2 y no e1_dilated
        new_edges = cv2.bitwise_and(e2, cv2.bitwise_not(e1_dilated))
        total_edges = int(cv2.countNonZero(e2))

        if total_edges == 0:
            return 0.0

        return int(cv2.countNonZero(new_edges)) / total_edges

    def _compute_confidence(self, ssim: float, edge_ratio: float,
                            ghost: float | None, skin) -> int:
        """Convierte métricas en puntuación 0-100."""
        score = 100

        # SSIM: muy bajo penaliza mucho
        if ssim < 0.5:
            score -= 40
        elif ssim < self.SSIM_POOR:
            score -= 25
        elif ssim < self.SSIM_GOOD:
            score -= 10
        elif ssim < self.SSIM_EXCELLENT:
            score -= 3

        # Bordes anormales
        if edge_ratio > 0.3:
            score -= 30
        elif edge_ratio > self.EDGE_EDGE_RATIO:
            score -= 15
        elif edge_ratio > 0.05:
            score -= 5

        # Marca de agua fantasma
        if ghost is not None:
            if ghost > 5.0:
                score -= 25
            elif ghost > 2.0:
                score -= 15
            elif ghost > 1.0:
                score -= 5

        # Piel sintética
        if skin.value is not None and skin.anchored_on == "given":
            if skin.verdict == "too smooth":
                score -= 20

        return max(0, min(100, score))

    def apply_verdict(self, key: str, score_result: dict) -> dict:
        """Guarda el veredicto de calidad en la tienda y actualiza estado si corresponde."""
        row = self.store.get(key)
        if row is None:
            return {"error": f"{key} no existe en la tienda"}

        # Guardar puntuación en nota de la tienda (como JSON)
        import json
        note = json.dumps({
            "quality": score_result,
        }, ensure_ascii=False)

        # Si es revisión obligatoria y aún no está en NEEDS_REVIEW, moverla
        if score_result["mandatory_review"]:
            if row.state not in {State.NEEDS_REVIEW, State.APPROVED, State.DELIVERED}:
                self.store.set_state(key, State.NEEDS_REVIEW, note)
        elif score_result["confidence"] >= self.CONFIDENCE_AUTO_APPROVE:
            # Auto-aprobado: pasar a CHECKED si estaba en GENERATED
            if row.state == State.GENERATED:
                self.store.set_state(key, State.CHECKED, note)

        return {
            "key": key,
            "confidence": score_result["confidence"],
            "mandatory_review": score_result["mandatory_review"],
            "defects": score_result["defects"],
            "metrics": score_result["metrics"],
        }