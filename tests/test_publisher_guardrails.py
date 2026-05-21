"""Tests de los guardrails del publisher.

Aunque la integración real con Meta esté pendiente, las reglas no negociables
deben estar testeadas desde el principio.
"""

import pytest

from src.draft import Draft
from src.publisher import HumanConfirmationRequired, publish


def test_publish_requires_human_confirmation():
    draft = Draft(id="t1", caption="hola", status="approved")
    with pytest.raises(HumanConfirmationRequired):
        publish(draft, human_confirmed=False)


def test_publish_requires_approved_status():
    draft = Draft(id="t2", caption="hola", status="draft")
    with pytest.raises(ValueError):
        publish(draft, human_confirmed=True)
