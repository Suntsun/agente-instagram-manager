"""Compone un borrador completo (caption + hashtags + cta + image_prompt) con Groq.

Lee la identidad de marca desde `context/` y devuelve un borrador JSON listo para
pasar por validadores y por el flujo de publicación.

Variables de entorno requeridas (leídas de `.env`):
    GROQ_API_KEY

Uso:
    python scripts/compose_caption.py \\
        --idea "Iorath, arquera primera del clan del Norte, antes de soltar la flecha" \\
        --pilar 1 \\
        --objetivo educar \\
        [--id 20260521-2100-iorath] \\
        [--model llama-3.3-70b-versatile] \\
        [--retries 1]

Salida:
    stdout → ruta del borrador guardado en `files/drafts/<id>.json`.
    stderr → progreso y errores.
Códigos de salida:
    0 OK · 1 entrada/configuración inválida · 2 fallo Groq · 3 validación local falló
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from upload_image import _load_env  # type: ignore


GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "llama-3.3-70b-versatile"

PILARES = {
    1: "Retratos heroicos",
    2: "Microhistorias del clan",
    3: "Duelos y comparativas",
    4: "Detrás de la guarida",
}

# Alineado con src/validators.ALLOWED_OBJECTIVES.
OBJETIVOS_VALIDOS = {"informar", "vender", "entretener", "educar"}

# Vocabulario vetado por context/tono.md §4 y restricciones.md.
PALABRAS_PROHIBIDAS = [
    "gatito mono", "ronroneo", "patitas", "minino", "gatete",
    "link en bio", "oferta", "descuento", "no te lo pierdas",
    "OMG", "literal",
]

EMOJIS_PROHIBIDOS = ["💸", "🚨", "‼️", "🤣", "😂", "💯"]

# Spam hashtags vetados por restricciones.md §6.
HASHTAGS_SPAM = {"#follow4follow", "#l4l", "#likeforlike", "#followforfollow", "#f4f"}

DISCLAIMER_IA = "Imagen generada por IA."

MAX_CAPTION_LEN = 2200
MAX_HASHTAGS = 30
MIN_HASHTAGS = 5

CONTEXT_FILES = ["marca.md", "tono.md", "pilares_contenido.md", "restricciones.md"]


def load_context(project_root: Path) -> str:
    parts: list[str] = []
    for name in CONTEXT_FILES:
        path = project_root / "context" / name
        if not path.is_file():
            raise FileNotFoundError(f"Falta context/{name}")
        parts.append(f"# === {name} ===\n\n{path.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)


def build_messages(idea: str, pilar: int, objetivo: str, contexto: str) -> list[dict]:
    pilar_nombre = PILARES[pilar]
    system = f"""Eres el redactor de la cuenta de Instagram @warrior.gatito (proyecto "GatitosWarriors", universo "Reinos Felinos").

Cumple TODAS las reglas de marca, tono, pilares y restricciones que vienen abajo. Si la idea entra en conflicto con alguna restricción, igualmente devuelve JSON pero con el caption iniciando con la cadena "[NO_PROCEDE]" y explicando el motivo en una sola línea.

Reglas:

{contexto}

---

Tu tarea: producir UN borrador para UN post de Instagram, devuelto como UN ÚNICO objeto JSON, sin texto fuera del JSON. La estructura exacta:

{{
  "caption": "string. Cuerpo del caption en español de España. Máximo {MAX_CAPTION_LEN} caracteres. Tono épico-juguetón cinemático. Debe incluir el CTA al final y terminar exactamente con una línea en blanco y la línea literal: '{DISCLAIMER_IA}'",
  "hashtags": ["#etiqueta1", "#etiqueta2", "..."],
  "cta": "string. Llamada a la acción final del caption, pregunta abierta.",
  "image_prompt": "string en inglés, listo para Pollinations/Flux. Estilo: epic fantasy painting, cinematic lighting, cat warrior portrait, dramatic mood. Sin marcas reales ni copyright."
}}

Reglas estrictas:
- Caption alineado con el pilar "{pilar_nombre}" y el objetivo "{objetivo}".
- Máximo 2 emojis en todo el caption. Solo de este set: ⚔️ 🏹 🛡️ 🌙 🔥 🐾. PROHIBIDOS: 💸 🚨 ‼️ 🤣 😂 💯.
- Sin CAPS para énfasis. Sin múltiples signos de exclamación.
- PROHIBIDAS las palabras: gatito mono, ronroneo, patitas, minino, gatete, link en bio, oferta, descuento, no te lo pierdas, OMG, literal.
- Entre {MIN_HASHTAGS} y {MAX_HASHTAGS} hashtags. Cada uno empieza por #, sin espacios, solo letras/dígitos/_. Sin spam (#follow4follow, #l4l, #f4f). Sin marcas reales (#Nike, #Disney, #Pokemon, #WarriorCats).
- El image_prompt va en inglés.
- Sin claims numéricos sobre la cuenta (ni "el primer", ni "los mejores").
- El caption DEBE terminar con: una línea en blanco + "{DISCLAIMER_IA}".

NO devuelvas texto fuera del JSON. NO uses bloques markdown (```)."""

    user = f"""Pilar: {pilar} — {pilar_nombre}
Objetivo: {objetivo}
Idea del post: {idea}

Genera el borrador JSON ahora."""

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def call_groq(messages: list[dict], api_key: str, model: str) -> dict:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.85,
        "max_tokens": 1500,
        "response_format": {"type": "json_object"},
    }
    print(f"Llamando a Groq (modelo={model})…", file=sys.stderr)
    resp = requests.post(GROQ_ENDPOINT, headers=headers, json=payload, timeout=60)
    if resp.status_code != 200:
        raise RuntimeError(f"Groq HTTP {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Respuesta Groq sin choices/message: {exc}")
    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Groq devolvió JSON inválido: {exc}\n--- contenido ---\n{content[:400]}")


def validate_local(payload: dict) -> list[str]:
    errors: list[str] = []
    caption = payload.get("caption")
    hashtags = payload.get("hashtags")
    cta = payload.get("cta")
    image_prompt = payload.get("image_prompt")

    if not isinstance(caption, str) or not caption.strip():
        errors.append("caption vacío o no es string.")
    if not isinstance(hashtags, list) or not hashtags:
        errors.append("hashtags vacío o no es lista.")
    if not isinstance(cta, str) or not cta.strip():
        errors.append("cta vacío o no es string.")
    if not isinstance(image_prompt, str) or not image_prompt.strip():
        errors.append("image_prompt vacío o no es string.")

    if errors:
        return errors

    if caption.lstrip().startswith("[NO_PROCEDE]"):
        errors.append(f"el modelo rechazó la idea: {caption.strip()[:200]}")
        return errors

    if len(caption) > MAX_CAPTION_LEN:
        errors.append(f"caption supera {MAX_CAPTION_LEN} caracteres ({len(caption)}).")

    if len(hashtags) > MAX_HASHTAGS:
        errors.append(f"hashtags supera {MAX_HASHTAGS} ({len(hashtags)}).")
    if len(hashtags) < MIN_HASHTAGS:
        errors.append(f"hashtags por debajo del mínimo {MIN_HASHTAGS} ({len(hashtags)}).")

    if DISCLAIMER_IA not in caption:
        errors.append(f"falta el disclaimer obligatorio '{DISCLAIMER_IA}' en el caption.")

    caption_lower = caption.lower()
    for word in PALABRAS_PROHIBIDAS:
        if word.lower() in caption_lower:
            errors.append(f"caption contiene palabra prohibida: '{word}'.")

    for emoji in EMOJIS_PROHIBIDOS:
        if emoji in caption:
            errors.append(f"caption contiene emoji prohibido: '{emoji}'.")

    hashtag_re = re.compile(r"^#[\w\d_]+$", flags=re.UNICODE)
    for h in hashtags:
        if not isinstance(h, str) or not hashtag_re.match(h):
            errors.append(f"hashtag malformado: {h!r}.")
            break
    for h in hashtags:
        if isinstance(h, str) and h.lower() in HASHTAGS_SPAM:
            errors.append(f"hashtag de spam vetado: '{h}'.")

    return errors


def build_draft(payload: dict, idea: str, pilar: int, objetivo: str, draft_id: str, model: str) -> dict:
    return {
        "id": draft_id,
        "type": "feed_vertical",
        "pilar": pilar,
        "pilar_nombre": PILARES[pilar],
        "objective": objetivo,
        "idea": idea,
        "caption": payload["caption"],
        "hashtags": payload["hashtags"],
        "cta": payload["cta"],
        "image_prompt": payload["image_prompt"],
        "media_path": "",
        "image_url": "",
        "confirmed_by_user": False,
        "status": "draft",
        "generated_by": f"groq:{model}",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z") or time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def default_draft_id(pilar: int) -> str:
    return time.strftime("%Y%m%d-%H%M") + f"-pilar{pilar}"


def compose(
    idea: str,
    pilar: int,
    objetivo: str,
    contexto: str,
    api_key: str,
    model: str,
    retries: int,
) -> tuple[dict | None, list[str]]:
    messages = build_messages(idea, pilar, objetivo, contexto)
    payload: dict | None = None
    errors: list[str] = []

    for attempt in range(retries + 1):
        payload = call_groq(messages, api_key, model)
        errors = validate_local(payload)
        if not errors:
            return payload, []
        print(f"Validación intento {attempt+1}: {len(errors)} error(es)", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        if attempt < retries:
            corrective = (
                "Tu salida anterior incumplió estas reglas:\n"
                + "\n".join(f"- {e}" for e in errors)
                + "\n\nCorrige TODAS y vuelve a emitir el JSON completo, sin texto fuera del JSON."
            )
            messages = messages + [
                {"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)},
                {"role": "user", "content": corrective},
            ]

    return payload, errors


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Genera borrador de caption con Groq.")
    parser.add_argument("--idea", required=True, help="Descripción de la idea del post.")
    parser.add_argument("--pilar", type=int, required=True, choices=[1, 2, 3, 4], help="Pilar 1-4.")
    parser.add_argument("--objetivo", required=True, choices=sorted(OBJETIVOS_VALIDOS),
                        help="Objetivo del post.")
    parser.add_argument("--id", dest="draft_id", default=None, help="ID del borrador (def. timestamp).")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Modelo Groq (def. {DEFAULT_MODEL}).")
    parser.add_argument("--retries", type=int, default=1, help="Reintentos si la validación falla (def. 1).")
    args = parser.parse_args(argv)

    if not args.idea.strip():
        print("FALLO: --idea vacía.", file=sys.stderr)
        return 1

    project_root = Path(__file__).resolve().parent.parent
    _load_env(project_root / ".env")

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        print("FALLO: GROQ_API_KEY no definida en .env ni en el entorno.", file=sys.stderr)
        return 1

    try:
        contexto = load_context(project_root)
    except FileNotFoundError as exc:
        print(f"FALLO: {exc}", file=sys.stderr)
        return 1

    try:
        payload, errors = compose(
            args.idea, args.pilar, args.objetivo, contexto, api_key, args.model, args.retries
        )
    except (RuntimeError, requests.RequestException) as exc:
        print(f"FALLO Groq: {exc}", file=sys.stderr)
        return 2

    if errors or payload is None:
        print("FALLO: validación local no superada tras reintentos.", file=sys.stderr)
        return 3

    draft_id = args.draft_id or default_draft_id(args.pilar)
    draft = build_draft(payload, args.idea, args.pilar, args.objetivo, draft_id, args.model)

    drafts_dir = project_root / "files" / "drafts"
    drafts_dir.mkdir(parents=True, exist_ok=True)
    out_path = drafts_dir / f"{draft_id}.json"
    out_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")

    print(str(out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
