"""Validador anti-evasión.

Detecta términos prohibidos en nombres de archivo y en código/configuración:
bibliotecas de automatización de navegador, scraping de Instagram, proxies
rotativos y técnicas de evasión de detección. Las restricciones provienen de
CLAUDE.md §4 y §9.

Uso:
    python scripts/validate_no_bot_evasion.py [ruta]

Si no se pasa ruta, escanea el directorio actual.

Devuelve:
    0  sin coincidencias
    1  se han encontrado coincidencias (se listan en stdout)
    2  ruta inválida

Decisiones:
- Solo se escanea el CONTENIDO de archivos de código y configuración
  (.py, .json, .toml, .yaml, .txt, .sh, .ps1, .js, .ts, .lock…). La
  documentación (.md, .rst) NO se escanea para evitar falsos positivos en
  bloques que describen lo prohibido.
- Los nombres de archivo se escanean para TODOS los archivos.
- Se excluyen directorios: .git, .venv, venv, __pycache__, node_modules,
  dist, build.
- Se excluye este propio script y `tests/test_validators.py` (que contiene
  los términos como casos de prueba).
"""

import os
import sys
from pathlib import Path


FORBIDDEN_TERMS = [
    "rotating_proxy",
    "proxychain",
    "stealth",
    "bot-detection",
    "undetected",
    "scrape_instagram",
    "instagram_scraper",
    "selenium",
    "playwright",
]

IGNORE_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "dist", "build"}

SCAN_EXTENSIONS = {
    ".py", ".pyw",
    ".json",
    ".yaml", ".yml",
    ".toml",
    ".cfg", ".ini",
    ".txt",
    ".sh", ".ps1", ".bat",
    ".js", ".ts", ".mjs", ".cjs",
    ".lock",
}

FILENAME_EXEMPT = {
    "validate_no_bot_evasion.py",
    "test_validators.py",
    "test_agent_evals.py",
}

# Archivos exentos por ruta relativa: contienen los términos prohibidos como
# reglas de bloqueo, no como uso. Sin esto, generarían falsos positivos.
PATH_EXEMPT_RELATIVE = {
    Path(".claude") / "settings.json",
}


def scan_filename(path: Path) -> list[tuple[str, str]]:
    name_lower = path.name.lower()
    return [(term, "filename") for term in FORBIDDEN_TERMS if term in name_lower]


def scan_content(path: Path) -> list[tuple[str, str, int]]:
    if path.suffix.lower() not in SCAN_EXTENSIONS:
        return []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    hits: list[tuple[str, str, int]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        lower = line.lower()
        for term in FORBIDDEN_TERMS:
            if term in lower:
                hits.append((term, line.strip()[:140], lineno))
                break
    return hits


def walk(root: Path) -> list[tuple[Path, str, str, int | None, str | None]]:
    findings: list[tuple[Path, str, str, int | None, str | None]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for fname in filenames:
            if fname in FILENAME_EXEMPT:
                continue
            path = Path(dirpath) / fname
            try:
                rel = path.relative_to(root)
            except ValueError:
                rel = path
            if rel in PATH_EXEMPT_RELATIVE:
                continue
            for term, _ in scan_filename(path):
                findings.append((path, "filename", term, None, None))
            for term, snippet, lineno in scan_content(path):
                findings.append((path, "content", term, lineno, snippet))
    return findings


def main(argv: list[str]) -> int:
    root = Path(argv[0]).resolve() if argv else Path.cwd()
    if not root.exists():
        print(f"Ruta no existe: {root}")
        return 2

    findings = walk(root)
    if not findings:
        print(f"validate_no_bot_evasion: sin coincidencias en {root}.")
        return 0

    print(f"validate_no_bot_evasion: {len(findings)} coincidencia(s) en {root}:\n")
    for path, where, term, lineno, snippet in findings:
        rel = path.relative_to(root) if path.is_relative_to(root) else path
        if where == "filename":
            print(f"  [FAIL] {rel}  (nombre de archivo contiene '{term}')")
        else:
            print(f"  [FAIL] {rel}:{lineno}  [{term}]  ->  {snippet}")
    print(
        "\nEstos términos están prohibidos por CLAUDE.md §4 (sin scraping, sin "
        "evasión de detección, sin navegadores automatizados contra Instagram)."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
