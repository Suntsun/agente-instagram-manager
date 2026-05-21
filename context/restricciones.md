# Restricciones de contenido

> Reglas vinculantes para **@warrior.gatito**. Los validadores (`scripts/validate_brand.py` y `validate_content.py`) las comprueban antes de cada publicación.

---

## 1. Claims permitidos

> Cuenta de ficción sin productos: no se hacen claims numéricos ni comparativos con la realidad. Toda cifra debe ser parte del lore, no una promesa real.

| Claim literal o patrón | Fuente / respaldo | Caduca el |
|---|---|---|
| (ninguno activo) | — | — |

**Reglas generales:**
- Si en un caption aparece un número (excepto fechas de lore o números de clan), el validador lo bloquea hasta tener entrada en esta tabla.
- "El primero/a", "el mejor/a", "el más rápido/a" solo se usan **referidos a personajes del lore**, nunca a la cuenta misma o al humano.

## 2. Claims prohibidos

- Cualquier afirmación que pueda interpretarse como real ("la cuenta de gatos guerreros más grande de Instagram", "1000 seguidores en una semana").
- Cualquier mención de ingresos, ventas, monetización, sponsoring.
- Promesas a la audiencia ("publicaremos todos los días", "100 personajes este año").

## 3. Disclaimers obligatorios

| Tipo de publicación | Disclaimer obligatorio |
|---|---|
| **Cualquier post con imagen** | Etiqueta visible en el caption: `Imagen generada por IA.` (puede ir al final, en su propia línea). |
| Post del Pilar 4 (Detrás de la guarida) | Además del disclaimer general, explicar brevemente el proceso si el post lo amerita. |
| Crisis / aviso meta | Texto declarado, sin lore. |

## 4. Competencia

**¿Mencionamos a competidores?:** no
**Si sí, cómo se les nombra:** —
**Comparativas directas permitidas:** no
**Condiciones para comparativas:** —

## 5. Temas sensibles

| Tema | Política |
|---|---|
| Política / partidos | Nunca, ni en lore ni en metáfora. |
| Religión real | Nunca. La mitología del clan es ficticia y no se basa en religiones reales identificables. |
| Salud / consejos veterinarios | Nunca. Si alguien pregunta en comentarios sobre su gato real, redirigir a profesionales. |
| Datos personales | Nunca compartir datos del humano ni de la audiencia. |
| Crisis de actualidad / tragedias | Silencio. No se publica durante el día del suceso si toca al país objetivo de la audiencia. |
| Menores | No procede (no aparecen niños). |
| Violencia | Permitida solo en clave épica de fantasía (espada, arco, batalla). Sin sangre realista, sin gore, sin tortura. |
| Animales sufriendo en clave realista | Nunca. Los gatos del lore pueden caer en combate épico, pero no se muestra suplicio. |

## 6. Hashtags vetados

- Cualquier hashtag de spam ("#follow4follow", "#likeforlike", "#l4l").
- Hashtags marcados como restringidos por Instagram (cambian; revisar antes si hay duda).
- Hashtags políticos, religiosos o de causas sociales reales.
- Hashtags de marcas comerciales reales (`#Nike`, `#Disney`, etc.).

## 7. Imágenes y derechos

- Todas las imágenes se generan con IA (Pollinations / Flux) y se alojan en Cloudinary (`dnrtrorqq`).
- No se usan imágenes con copyright de terceros, ni se hace referencia visual directa a personajes con copyright (Pokémon, Warrior Cats™ de Erin Hunter, etc.). Aunque el nombre de la cuenta evoca el universo "Warrior Cats", el lore propio es independiente y debe diferenciarse explícitamente cuando sea necesario.
- Música en reels: solo el catálogo licenciado de Instagram. (No procede de momento, sin reels.)

## 8. Regulación sectorial

**¿Sector regulado?:** no.

## 9. Propiedad intelectual y declaración de IA

- Toda imagen lleva el disclaimer **"Imagen generada por IA."** en el caption (§3).
- Si en algún post se cita una frase de un autor real, va con atribución explícita en el cuerpo del caption.
- El nombre "GatitosWarriors" y el universo "Reinos Felinos" son originales del proyecto. No se cruzan con marcas existentes.

## 10. Crisis y borrado

**Quién tiene autoridad para pedir despublicar un post:** Mahes (único responsable).
**Plazo máximo de actuación tras petición:** 24 h.
**Cómo se notifica el borrado al equipo:** N/A (proyecto unipersonal).
**Quién comunica al exterior (si aplica):** Mahes, con un post del Pilar 4 si procede.

---

## Cómo el agente debe usar este archivo

- **Al crear** (`crear-publicacion-instagram`): evitar de antemano vocabulario prohibido, claims no respaldados, hashtags vetados y temas de §5.
- **Al validar** (`validar-publicacion-instagram`):
  - Comprobar todo claim numérico/comparativo contra §1.
  - Buscar hashtags vetados de §6.
  - Exigir el disclaimer **"Imagen generada por IA."** de §3.
  - Si el borrador toca un tema de §5: detener la validación y pedir aprobación humana explícita.
- **Al publicar** (`publicar-instagram`): si cualquier comprobación de §1–§9 ha quedado sin verificar, no se publica.
