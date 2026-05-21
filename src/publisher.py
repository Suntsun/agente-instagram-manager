"""Publicación vía Instagram Graph API.

Reglas no negociables:
- Solo se publica con confirmación humana explícita (`human_confirmed=True`).
- Solo se usa la Instagram Graph API oficial (Meta).
- Nada de scraping, navegadores automatizados ni endpoints no documentados.
- El token se lee del entorno y nunca se loguea.
"""

from .draft import Draft


class HumanConfirmationRequired(PermissionError):
    """Se intentó publicar sin confirmación humana explícita."""


def publish(draft: Draft, human_confirmed: bool) -> dict:
    if not human_confirmed:
        raise HumanConfirmationRequired(
            "La publicación requiere confirmación humana explícita."
        )
    if draft.status != "approved":
        raise ValueError(
            f"El borrador debe estar en estado 'approved'; está en '{draft.status}'."
        )
    raise NotImplementedError("Integración con Instagram Graph API pendiente.")
