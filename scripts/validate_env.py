"""Validador de variables de entorno.

Comprueba que existen las variables necesarias para usar la Instagram Graph API.
Comprueba que `ALLOW_PUBLISH=true` solo se usa cuando hay intención de publicar
(flag `--for-publishing`).

NUNCA imprime el valor de tokens ni IDs sensibles — solo "definida" / "no definida".

Uso:
    python scripts/validate_env.py
    python scripts/validate_env.py --for-publishing

Códigos de salida:
    0  todas las comprobaciones requeridas pasan
    1  faltan variables requeridas
    2  ALLOW_PUBLISH inconsistente con la intención declarada
"""

import os
import sys


REQUIRED_VARS = ["META_ACCESS_TOKEN", "IG_USER_ID", "META_API_VERSION"]
SENSITIVE_VARS = {"META_ACCESS_TOKEN", "IG_USER_ID"}


def report_status() -> list[str]:
    missing: list[str] = []
    for var in REQUIRED_VARS:
        value = os.environ.get(var)
        if not value:
            print(f"  [FAIL] {var}: no definida")
            missing.append(var)
        elif var in SENSITIVE_VARS:
            print(f"  [OK] {var}: definida (valor oculto)")
        else:
            print(f"  [OK] {var}: {value}")
    return missing


def check_publish_flag(for_publishing: bool) -> int:
    allow = os.environ.get("ALLOW_PUBLISH", "").strip().lower() == "true"
    if for_publishing and not allow:
        print(
            "  [FAIL] Se ejecuta con --for-publishing pero ALLOW_PUBLISH no es 'true'.\n"
            "    Publicar exige activar el flag explícitamente."
        )
        return 2
    if allow and not for_publishing:
        print(
            "  [FAIL] ALLOW_PUBLISH=true detectado, pero NO se ha pasado --for-publishing.\n"
            "    ALLOW_PUBLISH solo debe activarse en el momento concreto de publicar.\n"
            "    Desactívalo (`ALLOW_PUBLISH=false` o eliminar) si no vas a publicar ahora."
        )
        return 2
    if for_publishing and allow:
        print("  [OK] ALLOW_PUBLISH=true y --for-publishing: publicación habilitada para esta ejecución.")
    else:
        print("  [OK] ALLOW_PUBLISH inactivo (modo seguro, no se publicará).")
    return 0


def main(argv: list[str]) -> int:
    for_publishing = "--for-publishing" in argv

    print("validate_env: comprobando variables de entorno…")
    missing = report_status()
    if missing:
        print(f"\nFALLO: faltan variables requeridas: {', '.join(missing)}")
        return 1

    rc = check_publish_flag(for_publishing)
    if rc != 0:
        return rc

    print("\nOK — variables de entorno coherentes con la intención declarada.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
