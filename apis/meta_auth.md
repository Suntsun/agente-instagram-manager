# Autenticación contra Meta / Instagram

Cómo el agente se autentica para usar la Instagram Graph API. Resume **qué se necesita**, **qué se exige de la cuenta**, y **qué nunca se hace** (commitear secrets, sortear permisos, etc.).

---

## 1. Variables de entorno

Todas las credenciales se leen del entorno (`.env` local, **nunca** del repositorio). Plantilla en `.env.example`. Validación con `python scripts/validate_env.py [--for-publishing]`.

| Variable | Obligatoria | Sensible | Descripción |
|---|---|---|---|
| `META_ACCESS_TOKEN` | Sí | **Sí** | Token de acceso de **larga duración** del usuario propietario de la app. |
| `IG_USER_ID` | Sí | Sí (identificador) | Instagram Business Account ID. Numérico, sin prefijo. |
| `META_API_VERSION` | Sí | No | Versión de Graph API a usar (ej. `v22.0`). |
| `ALLOW_PUBLISH` | Solo al publicar | No | Debe ser exactamente `true` **únicamente** en el momento de publicar; cualquier otro valor bloquea. |
| `MEDIA_BASE_URL` | Opcional | No | URL pública base si el media se aloja en un host propio accesible por Meta. |

`META_ACCESS_TOKEN` e `IG_USER_ID` **no se imprimen** por ningún script (ver `validate_env.py`).

## 2. Reglas sobre secrets

- `.env` está en `.gitignore`. **Nunca commitear `.env`** ni ningún archivo con tokens.
- **Nunca commitear tokens** dentro de código, docstrings, comentarios, tests, fixtures, ejemplos ni issues.
- **Nunca pegar el token en chat o documentación interna** que viva en el repositorio.
- **Nunca loguear el token**, ni completo ni parcial, ni en stdout, ni en archivos, ni en `resultado_publicacion.json`.
- Si se detecta un token en un diff staged: **abortar el commit**, rotar el token afectado, y limpiar el historial si llegó a empujarse.
- Para entornos compartidos (CI, despliegues), usar un secret manager o variables de entorno del proveedor. Nunca dejar `.env` en imágenes ni en artefactos.

## 3. Autorización de la cuenta

Antes de cualquier llamada de publicación, la cuenta destino debe cumplir **todo lo siguiente**:

- Tipo de cuenta: **Business** o **Creator**. Una cuenta personal **no** puede publicar vía Graph API.
- Vinculada a una **página de Facebook** propiedad del mismo titular.
- App de Meta creada y en propiedad del titular, con los permisos abajo aprobados.
- El usuario que generó el token tiene rol con permiso sobre la página y la cuenta de IG.

Cómo verificarlo manualmente:

```
GET https://graph.facebook.com/{META_API_VERSION}/{IG_USER_ID}
    ?fields=username,account_type
    &access_token={META_ACCESS_TOKEN}
```

`account_type` debe devolver `BUSINESS` o `MEDIA_CREATOR`. Cualquier otro valor → no se publica.

## 4. Permisos de la app

La publicación depende de **permisos oficialmente aprobados** por Meta para la app, no de hacks locales:

| Permiso | Para qué |
|---|---|
| `instagram_basic` | Leer datos básicos de la cuenta. |
| `instagram_content_publish` | Publicar contenido. **Sin este, no hay publicación posible.** |
| `pages_show_list` | Listar páginas del titular. |
| `pages_read_engagement` | Leer información de la página vinculada. |

Si la app está en modo **Development**, solo los usuarios añadidos como testers/admins/devs pueden usar la API. Para uso en producción se requiere **App Review** de Meta y la app en modo **Live**.

El agente **no** intenta saltarse esto. Si falta un permiso, la respuesta de Meta lo indicará (`(#10) permission denied` o similar) y el agente se detiene.

## 5. Tokens

- **Solo tokens de larga duración** del usuario propietario. Los tokens cortos (1 h) no se usan en este proyecto.
- **Renovación**: cuando el token está próximo a expirar (~60 días por defecto), Meta exige refrescarlo manualmente desde el Graph API Explorer o vía endpoint de intercambio. **No automatizar la rotación** sin el visto bueno del titular.
- **Revocación**: si se sospecha que un token se ha filtrado, revocar inmediatamente desde Business Settings de Meta y generar uno nuevo. Actualizar `.env` local y los entornos donde corra el agente.
- **Un token por entorno**: no compartir el mismo token entre máquinas o desarrolladores. Reduce el blast radius si uno se ve comprometido.

## 6. Flag de publicación

`ALLOW_PUBLISH` es una salvaguarda extra sobre las propias comprobaciones del flujo:

- En desarrollo, validación y revisión: `ALLOW_PUBLISH=false` (o no definida).
- **Solo en el momento concreto de publicar** se pone a `true`, idealmente exportada *ad hoc* para la ejecución concreta, no escrita de forma permanente en `.env`.
- `validate_env.py` falla con exit 2 si el flag está activo sin `--for-publishing`, o viceversa.

La confirmación humana explícita exigida por `publicar-instagram` es **independiente** de este flag: ambos son necesarios, ninguno suficiente por sí solo.

## 7. Diagnóstico rápido

Si la publicación falla por autenticación o permisos, comprobar en este orden:

1. `python scripts/validate_env.py --for-publishing` → variables coherentes.
2. `account_type` de la cuenta (Business / Creator).
3. La página de Facebook sigue vinculada a la cuenta de IG.
4. La app de Meta tiene `instagram_content_publish` aprobado y está en modo apropiado (Live para producción).
5. El token no ha expirado ni ha sido revocado.
6. El `IG_USER_ID` del `.env` corresponde a la cuenta de IG, no a la página de Facebook (es un error común).

## 8. Lo que NO se hace

- No se intenta autenticar contra Instagram con usuario/contraseña.
- No se almacenan cookies, sesiones de navegador ni nada que parezca a un "login simulado".
- No se solicita permisos por canales no oficiales (clientes alternativos, libs no soportadas).
- No se comparten tokens entre cuentas distintas, ni se reutiliza un token "que iba bien" tras una rotación.
- No se guardan tokens en variables de entorno globales del sistema (`setx` en Windows, `~/.zshrc`); solo en archivos `.env` locales del proyecto.

## 9. Referencias internas

- Plantilla de variables: `.env.example`.
- Validador: `scripts/validate_env.py`.
- Flujo de publicación: [`instagram_graph_api.md`](./instagram_graph_api.md).
- Reglas operativas: `CLAUDE.md` §4, §8, §9, §11.
- Skill que consume estas credenciales: `.claude/skills/publicar-instagram/SKILL.md`.
