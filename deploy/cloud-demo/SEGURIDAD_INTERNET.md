# Kardex V10 Cloud DEMO — Protección de Internet

Revisión de la release candidata `release/v10-cloud-demo-rc`. **No se modificó Cloudflare ni se publicó DNS ni túnel**: este documento
es el procedimiento y la lista de verificación para hacerlo cuando el propietario lo apruebe.

## 1. Topología

```
Invitado ─HTTPS─▶ Cloudflare (Access · WAF · límite de solicitudes · TLS)
                     │ túnel SALIENTE (sin puertos entrantes en el VPS)
                     ▼
VPS  cloudflared ──red borde──▶ web (Caddy :8080) ──red interna (sin salida a Internet)──▶ api :8020 ──▶ db :5432
```

| Servicio | Puertos publicados | Red | Internet saliente |
|---|---|---|---|
| db (PostgreSQL 18) | ninguno | interna | no |
| api (FastAPI) | ninguno | interna | **no** (SUNAT inalcanzable) |
| web (Caddy) | `127.0.0.1:8080` (solo túnel SSH del operador) | interna + borde | sí (solo como cliente; no lo usa) |
| cloudflared | ninguno (métricas en 127.0.0.1 del contenedor) | borde | sí (túnel hacia Cloudflare) |

Firewall del VPS: solo SSH entrante (`ufw default deny incoming; ufw allow OpenSSH; ufw enable`). No se abren 80/443.
`scripts/estado.sh` falla si algún puerto queda publicado fuera de 127.0.0.1 o si la API puede salir a Internet.

## 2. Cloudflare Access ANTES del túnel (orden obligatorio)

1. **Zero Trust → Access → Applications → Add an application → Self-hosted**
   - Dominio: `app.ganvexa.online` (todo el host, sin rutas excluidas).
   - Duración de sesión: 8 h (igual que el token de Kardex).
   - Política **Allow** «Invitados Kardex DEMO»: *Include → Emails* = lista explícita de invitados. Sin `Everyone`, sin `Bypass`,
     sin «Service Auth» y sin reglas por IP. Opcional: *Require → Country = Peru*.
   - Método de identidad: One-time PIN (código por correo). Sin proveedores sociales abiertos.
   - Copiar el **Application Audience (AUD) Tag** y el nombre del equipo (`<equipo>.cloudflareaccess.com`).
2. **Networks → Tunnels → Create a tunnel (Cloudflared)** `kardex-demo`; guardar el token en el VPS, fuera de Git:
   `umask 077; printf 'TUNNEL_TOKEN=%s\n' '<token>' > secrets/cloudflared.env`.
3. **Public hostname** del túnel: `app.ganvexa.online` → `HTTP` → `web:8080`, y en *Additional application settings → Access*
   activar **Protect with Access** con el nombre del equipo y el AUD Tag del paso 1. Así **el conector valida el JWT de Access
   (`Cf-Access-Jwt-Assertion`) en el origen** y rechaza cualquier solicitud sin un token válido de esa aplicación, aunque una
   política se configure mal. (La API no puede validarlo por sí misma: no tiene salida a Internet para leer las claves de Access.)
   Este paso crea el CNAME: es el único cambio de DNS.
4. `scripts/iniciar.sh` (levanta cloudflared porque existe `secrets/cloudflared.env`) y verificar (§8).

## 3. HTTPS

- El certificado público lo emite y termina Cloudflare (Universal SSL). Entre cloudflared y Caddy el tráfico va dentro del VPS
  (red Docker), nunca por Internet.
- SSL/TLS → Edge Certificates: **Always Use HTTPS = On**, **Minimum TLS = 1.2**, HSTS en el borde opcional (Caddy ya envía
  `Strict-Transport-Security: max-age=31536000`).

## 4. Sesiones, cookies, CORS y CSRF

| Tema | Configuración |
|---|---|
| Sesión de Kardex | Token Bearer JWT HS256 firmado con `secrets/jwt_secret`, 8 h; lleva la versión de sesión del usuario: cambio o restablecimiento de contraseña, cambio de rol o desactivación lo invalidan al instante |
| Cookies | Kardex no usa cookies. La única es `CF_Authorization` de Access (Secure, HttpOnly, la pone el borde) |
| CSRF | Sin credenciales automáticas (no hay cookie de sesión de Kardex): otro sitio no puede hacer solicitudes autenticadas |
| CORS | Desactivado: `KARDEX_CORS_ORIGENES=""` en `compose.yaml`; web y `/api` comparten origen detrás de Caddy |
| XSS | CSP `default-src 'self'`, `frame-ancestors 'none'`, `X-Frame-Options DENY`, `nosniff`, `Referrer-Policy no-referrer` (Caddyfile) |
| Documentación de la API | `/docs`, `/redoc` y `/openapi.json` desactivados (`KARDEX_OCULTAR_DOCS=1`) |
| `/api/estado` | Solo `{"estado","base_datos"}`; ya no devuelve el usuario de base de datos ni mensajes de error internos (503 si la base no responde) |
| Contraseñas | 8–128 caracteres sin el usuario; temporales con cambio obligatorio, **vencen a las 24 h** (alta por el operador: 72 h) y **abren una sola sesión** |

## 5. Intentos repetidos de inicio de sesión (tres capas)

1. **Cloudflare Access**: solo los correos invitados llegan a la pantalla de ingreso.
2. **Kardex, por cuenta**: 5 fallos → cuenta bloqueada 15 min (auditado `BLOQUEO_POR_INTENTOS`).
3. **Kardex, por IP** (`KARDEX_LOGIN_LIMITE_IP=1`): 20 fallos o 60 intentos por IP en 15 min → `429` con `Retry-After`, aunque la
   contraseña sea correcta. Frena a quien prueba una contraseña contra muchas cuentas, algo que el bloqueo por cuenta no ve.
   La IP es la que Caddy obtiene de `Cf-Connecting-Ip` (la fija el borde de Cloudflare) y reenvía siempre sobrescrita en
   `X-Kardex-Ip-Cliente`; el cliente no puede elegirla.
4. **Regla de límite en el borde (preparada, NO aplicada)** — Security → WAF → Rate limiting rules → Create:
   - Expresión: `(http.host eq "app.ganvexa.online" and http.request.uri.path eq "/api/auth/login" and http.request.method eq "POST")`
   - Contar por: IP. Umbral y bloqueo según el plan: Free → 5 solicitudes / 10 s, bloquear 10 s; Pro o superior → 10 solicitudes /
     1 min, bloquear 10 min.
   - Opcional: regla similar para `/api/auth/cambiar-clave`.

## 6. GRE siempre DEMO, sin SUNAT

- `KARDEX_GRE_MODO=DEMO` y `KARDEX_GRE_ENTORNO=ENSAYO` están fijados en el ancla `x-entorno-api` de `compose.yaml` (api, init, seed).
  Con DEMO el servidor deshabilita el adaptador SUNAT oficial, la configuración oficial y la custodia de producción; el firmante
  solo acepta certificados autofirmados con `SINTETICO`; `DESPACHO_REAL_AUTORIZADO`/`MODO_REAL_HABILITABLE` siguen en `False`.
- La red `interna` es `internal: true`: la API no tiene ruta a Internet (verificado por `scripts/estado.sh` contra hosts de SUNAT).
- Los envíos van al simulador local; tickets y CDR son sintéticos (`SIMULADO-*`); `gre_outbox_5e` debe tener 0 filas no simuladas.

## 7. Ninguna credencial auténtica

- `instalar.sh` genera todos los secretos en el VPS (`openssl rand`); ninguno está en Git, en las imágenes ni en el paquete.
- Credenciales SOL y certificados de la GRE: solo ficticios (`init gre` genera certificados sintéticos por RUC).
- El paquete de la release se revisó con un escaneo de claves privadas, `.p12/.pfx/.pem`, tokens y archivos de secretos (RELEASE_RC.md).

## 8. Lista de verificación antes de invitar a nadie

- [ ] `scripts/estado.sh` = PASS (sin puertos públicos, API sin salida, GRE en DEMO).
- [ ] Aplicación de Access creada y política Allow con correos explícitos (sin Everyone/Bypass).
- [ ] *Protect with Access* activo en el public hostname con el AUD correcto.
- [ ] Desde un navegador sin sesión: `https://app.ganvexa.online` redirige a `<equipo>.cloudflareaccess.com`.
- [ ] `curl -s -o /dev/null -w '%{http_code}' https://app.ganvexa.online/api/estado` sin cookie de Access ≠ 200 (302/403).
- [ ] Con un correo NO invitado: Access niega el ingreso.
- [ ] Con un correo invitado: carga `/login`; `/api/estado` devuelve solo `estado` y `base_datos`; `/docs` = 404.
- [ ] Regla de límite del borde creada; 6 ingresos fallidos seguidos desde una IP reciben 429.
- [ ] Encabezados presentes: `Content-Security-Policy`, `Strict-Transport-Security`, `X-Frame-Options: DENY`.
- [ ] Respaldo externo cifrado probado (RESPALDO_Y_RECUPERACION.md §6).
