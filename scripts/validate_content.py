"""Validador de contenido ejecutable.

Comprueba reglas de plataforma:
- Longitud del caption (<=2200).
- Número de hashtags (<=30).
- Tipo de media compatible con el formato elegido.
- Que `media_path` exista si aplica.

Uso:
    python scripts/validate_content.py files/drafts/<id>.md

Skeleton — pendiente de implementar.
"""

import sys


def main(argv: list[str]) -> int:
    print("validate_content.py — skeleton, no implementado todavía.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
