"""Compare measured points and prepare a local sewing review sheet."""

from decimal import Decimal, InvalidOperation

POINTS = {"bust": "Bust", "waist": "Waist", "hips": "Hips", "length": "Length"}
INCH = Decimal("2.54")


def _number(value, scale, allow_zero=False):
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value).strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError("Enter measurements as numbers.") from None
    if not number.is_finite() or not 0 <= number <= 500 or (not number and not allow_zero):
        raise ValueError("Check the measurement and the selected unit.")
    converted = number * scale
    if converted > 500 or (number and converted < Decimal("0.000001")):
        raise ValueError("Check the measurement and the selected unit.")
    return converted


def fit_report(payload):
    if not isinstance(payload, dict) or payload.get("unit") not in {"cm", "in"}:
        raise ValueError("Choose centimeters or inches.")
    unit = payload["unit"]
    scale = INCH if unit == "in" else Decimal(1)
    rows = []
    for key, label in POINTS.items():
        source = payload.get(key, {})
        if not isinstance(source, dict):
            raise ValueError("Check the measurement fields.")
        dress = _number(source.get("dress"), scale)
        body = _number(source.get("body"), scale)
        ease = _number(source.get("ease"), scale, allow_zero=True) if key != "length" else None
        gap = body - dress if body is not None and dress is not None else None
        target = body + ease if body is not None and ease is not None else None
        change = target - dress if target is not None and dress is not None else None
        visualize = source.get("visualize") is True and gap is not None
        amount = change if change is not None else gap
        values = dict(dress=dress, body=body, ease=ease, gap=gap, target=target, change=change,
                      visual_change=amount if visualize else None)
        rows.append({
            "point": key, "label": label, "visualize": visualize,
            "cm": {name: float(value) if value is not None else None for name, value in values.items()},
            "display": {name: round(float(value / scale), 2) if value is not None else None
                        for name, value in values.items()},
        })
    return {"unit": unit, "rows": rows, "status": "Visual estimate. Sewing review required."}


def fit_prompt(report):
    changes = []
    for row in report["rows"]:
        amount = row["cm"]["visual_change"]
        if not amount:
            continue
        direction = ("lengthen" if amount > 0 else "shorten") if row["point"] == "length" else (
            "add room" if amount > 0 else "take in")
        changes.append(f"{row['label']}: visually {direction} by approximately {abs(amount):.2f} cm.")
    if not changes:
        return ""
    return (
        "\nShow these proposed adjustments to the garment on the existing person, preserving her body, "
        "identity and pose. Preserve the dress design, materials and details. The amounts guide a visual "
        "illustration only. Do not print measurements on the image.\n" + "\n".join(changes)
    )


def fit_sheet(report):
    unit = report["unit"]
    lines = ["DBLA Fit Preview", "", report["status"], "",
             f"All values in {unit}. A positive difference means more room or length is needed.", ""]
    for row in report["rows"]:
        lines.append(row["label"])
        for field, label in (("dress", "Finished dress"), ("body", "Client"), ("gap", "Body minus dress"),
                             ("ease", "Desired ease"), ("target", "Target"), ("change", "Target minus dress"),
                             ("visual_change", "Change selected for the image")):
            if row["point"] == "length" and field in {"ease", "target", "change"}:
                continue
            value = row["display"][field]
            lines.append(f"  {label}: {value if value is not None else 'Not measured or selected'}")
        lines.append("")
    lines.append("Before altering the dress, check seam allowance, closure, lining and structure in person.")
    return "\n".join(lines) + "\n"
