# companion-api

API de COMPANION Mitsu: sistema de inventarios y punto de venta multi-tenant que opera sin internet. Python, Django y Django REST Framework sobre PostgreSQL. Aquí viven la API, los permisos, la auditoría, la sincronización con PowerSync, el módulo de tickets por WhatsApp, el entorno local con Docker y la documentación en `docs/`.

Este README es el **tablero del repositorio**: fases, subfases y su estado. El alcance actual es el **esqueleto**, no el producto completo.

> Las instrucciones para levantar el proyecto en menos de cinco comandos se agregan en la subfase 2.3, cuando exista algo que levantar.

## Para cualquier IA que trabaje aquí: leer primero

1. Lee este archivo completo y [CLAUDE.md](CLAUDE.md) antes de tocar nada. Este tablero es la fuente de verdad sobre qué sigue en este repositorio.
2. **Lo primero es la base de datos.** Lee [docs/convenciones-bd.md](docs/convenciones-bd.md) y [docs/erd.md](docs/erd.md). Las reglas de la base las dictó el propietario y no se cambian sin que él lo pida.
3. Trabaja en la **primera subfase sin marcar** de la primera fase no completada. No adelantes fases.
4. Al empezar una fase ponla en 🟡 En curso. Al terminar una subfase, marca su casilla.
5. Una fase pasa a ✅ Completada solo si se cumplió su criterio de cierre y **ejecutaste** lint, tipos y pruebas. Reporta el resultado real aunque algo falle.
6. Si algo te bloquea, pon la fase en ⛔ Bloqueada y anota el motivo en [Preguntas abiertas](#preguntas-abiertas).
7. Si algo es ambiguo, pregunta. No inventes la API del proyecto de WhatsApp ni la de PowerSync: léelas del código o de la documentación oficial.
8. No cambies el alcance por iniciativa propia. Lo que detectes fuera de alcance va como recomendación aparte.
9. Al cerrar tu sesión, agrega una línea a la [Bitácora](#bitácora).

Estados: ⬜ Pendiente · 🟡 En curso · ✅ Completada · ⛔ Bloqueada

## Reglas de commits y autoría (obligatorias)

- **Ningún commit puede tener como autor ni como coautor a una IA.** El autor es siempre el nombre y correo que el propietario ya tiene configurados en Git.
- Prohibido en commits, pull requests y archivos: `Co-authored-by` de cualquier IA (Claude, Codex, Copilot u otra), `Generated-by`, "Created with AI", "Generated with ...", nombres de bots o agentes y cualquier firma automática. Si tu herramienta la agrega por defecto, quítala antes de confirmar.
- Nunca modifiques `user.name`, `user.email`, claves SSH, firmas GPG, credenciales ni tokens.
- No hagas commit, push, merge, rebase, tags ni pull requests sin instrucción explícita del propietario.
- Antes de cada commit muestra: archivos modificados, resumen, pruebas ejecutadas, resultado de lint y compilación, rama actual y mensaje propuesto.
- **Formato del mensaje: `TIPO: descripción en español`.** Es el mismo que el propietario usa en sus otros proyectos. No se usa Conventional Commits.

  | Tipo | Cuándo |
  |------|--------|
  | `ADD:` | Algo nuevo: una función, un módulo, un archivo |
  | `MOD:` | Un cambio en algo que ya existía |
  | `FIX:` | La corrección de un error |
  | `UPD:` | Una actualización de contenido o de avance: el tablero de fases, datos sembrados |
  | `DOC:` | Documentación |

  La descripción dice qué cambió en lenguaje llano, empieza en minúscula y no lleva punto final. Si hace falta más detalle, va en el cuerpo del commit. Ejemplo: `ADD: guarda contra mezclas, la API no arranca si la base no es la del entorno`.
- Commits pequeños y atómicos: un solo cambio lógico cada uno.
- Nunca `push --force` sin autorización explícita.
- Después de cada commit verifica la autoría: `git log -1 --format="%an <%ae>%n%b"`. No debe aparecer ninguna IA.
- **Este repositorio es público y no tiene licencia:** todos los derechos reservados. Jamás se suben secretos, credenciales, archivos `.env` reales ni datos reales de clientes.

## Estado

| Fase | Nombre | Depende de | Estado |
|------|--------|------------|--------|
| 1 | Modelo de datos y plan técnico | — | 🟡 En curso |
| 2 | Repositorio y cimientos | — | 🟡 En curso |
| 3 | Proyecto base, entornos y Docker | 1 y 2 | ⬜ Pendiente |
| 4 | Capa `common` y esqueleto de módulos | 3 | ⬜ Pendiente |
| 5 | `iam` y autenticación | 4 | ⬜ Pendiente |
| 6 | `catalog`, módulo de referencia | 5 | ⬜ Pendiente |
| 7 | `customers` y `sales`: la venta mínima | 6 | ⬜ Pendiente |
| 8 | `sync` y PowerSync | 6 | ⬜ Pendiente |
| 9 | `messaging`, tickets por WhatsApp | 7 | ⬜ Pendiente |
| 10 | Cierre y verificación | 1 a 9 | ⬜ Pendiente |

## Decisiones fijas de este repositorio

- Python estable más reciente compatible con Django LTS, DRF, drf-spectacular, django-filter, psycopg 3, Celery con Redis, pytest-django, factory-boy, ruff y mypy con django-stubs. Dependencias con uv y `pyproject.toml`, versiones fijadas.
- Un solo archivo de rutas, `config/urls.py`. Ningún módulo tiene su propio `urls.py`.
- **La base de datos sigue las reglas del propietario** ([docs/convenciones-bd.md](docs/convenciones-bd.md)): todo en español, cuatro esquemas (`cat`, `sis`, `ope`, `aud`), tablas `<esquema>_<tabla>`, llaves `id_<tabla>_pk` e `id_<tabla>_fk` con restricción nombrada, normalizada, cuatro campos de auditoría en cada tabla, bitácora con usuario y dirección IP, nunca se borra (estatus activo o inactivo) y sin índices hasta el millón de registros.
- **La estructura de la base se escribe en SQL**, en archivos numerados dentro de `db/migrations/`. Django solo lee y escribe tablas que ya existen: no se usan sus migraciones automáticas.
- **Tres usuarios de base de datos:** supervisor (migraciones y mantenimiento), lectura y actualización (la API) y solo lectura (PowerSync). El sistema se conecta únicamente con los dos últimos. Todo por variables de entorno.
- **Código en inglés, base en español.** Cada modelo declara su tabla y sus columnas en español. README, documentación y comentarios en español.
- Un módulo nunca importa los modelos de otro: se comunican por las funciones públicas de su `services.py` o por eventos de dominio.
- Permisos con un solo formato, `modulo.recurso.accion`, con las claves en español como se guardan en la base. Ejemplo: `catalogo.producto.inactivar`. No existe la acción "borrar".
- Un usuario tiene **un solo rol por negocio**, que se elige al darlo de alta.
- Firebase solo para identidad. La autorización vive aquí, nunca en custom claims.
- Sin facturación electrónica, CFDI ni PAC. Los impuestos se manejan en el catálogo para calcular el total del ticket.
- Sin scripts ni infraestructura de despliegue.

Estructura objetivo:

```
companion-api/
├── config/
│   ├── settings/            # base.py, dev.py, test.py
│   ├── urls.py              # único archivo de rutas
│   └── celery.py
├── common/                  # piezas base reutilizables
│   ├── models.py            # BaseModel, TenantModel (columnas comunes, estatus activo o inactivo)
│   ├── serializers.py       # BaseSerializer
│   ├── viewsets.py          # ResourceViewSet
│   ├── permissions.py       # HasModulePermission
│   ├── services.py          # BaseService
│   ├── tenancy.py           # variables de sesión de la base y aislamiento entre negocios
│   ├── events.py            # eventos de dominio pendientes de publicar
│   └── testing.py           # fábricas y fixtures base
├── modules/<modulo>/        # apps.py, models.py, serializers.py, viewsets.py,
│                            # services.py, permissions.py, tests/
├── db/
│   └── migrations/          # estructura de la base en SQL: un archivo numerado y su reversa
├── powersync/               # configuración y reglas de sincronización, por entorno
├── docker/                  # Docker Compose de dev y test
├── docs/                    # modelo de datos, ADRs, contrato OpenAPI, glosario
├── Makefile
└── pyproject.toml
```

Módulos de código: `iam`, `org`, `subscriptions`, `catalog`, `inventory`, `purchasing`, `sales`, `cash`, `customers`, `quotes_orders`, `employees`, `commissions`, `finance`, `messaging`, `audit`, `sync`. Los esquemas de la base no siguen a los módulos; `docs/erd.md` indica qué módulo administra cada tabla.

## Entornos

| Recurso | dev | test |
|---------|-----|------|
| Base de operación | `companion_pos_dev` | `companion_pos_test` |
| Servicio y almacenamiento de PowerSync | Instancia propia | Instancia propia |
| Firebase Auth | Emulador local | El proyecto de Firebase que el propietario ya usa en otro de sus proyectos (companero-rol) |

- `COMPANION_ENV` (`dev` o `test`) decide la configuración.
- Credenciales distintas por entorno, nunca compartidas ni subidas al repositorio. Cada entorno tiene sus tres usuarios de base de datos.
- pytest crea y borra su propia base temporal. Nunca toca las bases de `dev` ni de `test`.
- Mitsu Asistente no se levanta aquí: cada entorno se conecta a él solo por variables de entorno. Su código y su base no se tocan.
- La base del DWH queda **diferida** junto con el repositorio companion-dwh.

## Fases y subfases

### Fase 1: Modelo de datos y plan técnico

**Estado:** 🟡 En curso. Segunda versión entregada el 2026-12-13, con las reglas del propietario; falta que confirme los puntos pendientes.

**Objetivo:** revisar y aprobar la base de datos antes de construir sobre ella. El propietario puede modificarla.

- [x] **1.1 Convenciones de la base.** `docs/convenciones-bd.md`, segunda versión: las catorce reglas del propietario y cómo se aplican.
- [x] **1.2 Modelo por esquema.** `docs/erd.md`, segunda versión: 112 tablas en cuatro esquemas, 55 de ellas en el esqueleto, con la serie de permisos.
- [x] **1.3 Datos que bajan a cada dispositivo.** Columna "Baja al dispositivo" y resumen final de `docs/erd.md`.
- [ ] **1.4 Revisión con el propietario.** Primera ronda aplicada el 2026-12-13. Falta confirmar los puntos P1 a P9 de `docs/convenciones-bd.md` y M1 a M11 de `docs/erd.md`, y registrar cada respuesta en "Decisiones tomadas".
- [ ] **1.5 Plan técnico.** Versiones fijadas (Python, Django LTS, PostgreSQL); el comando que aplica las migraciones en SQL; cómo se declara cada modelo sobre su tabla y la prueba que los compara contra la base; cómo se generan las llaves UUIDv7 en el servidor y en los clientes; cómo convive la guarda contra mezclas con la base temporal de pytest; y la propuesta de login con Google para Android, web y Tauri.
- [ ] **1.6 Aprobación.** El propietario aprueba por escrito el modelo y el plan técnico.

**Criterio de cierre:** `docs/erd.md` y `docs/convenciones-bd.md` aprobados por el propietario, y plan técnico aprobado.

### Fase 2: Repositorio y cimientos

**Estado:** 🟡 En curso

**Objetivo:** que el repositorio exista en GitHub con sus reglas, herramientas de calidad y CI.

- [x] **2.1 Repositorio local.** `git init` con la rama `main` y primer commit con el propietario como único autor (2026-12-13).
- [ ] **2.2 Publicarlo en GitHub.** `gh repo create` como repositorio **público**, sin licencia.
- [ ] **2.3 Archivos base.** Hecho: `CLAUDE.md` con las reglas de código, de commits y de la base, `.gitignore` y `.editorconfig`. Falta: `.env.dev.example` y `.env.test.example` sin secretos reales, y la sección de cómo levantarlo en este README.
- [ ] **2.4 Herramientas de Python.** `pyproject.toml` con uv, ruff, mypy estricto y pytest, con una prueba de humo. Necesita las versiones de la subfase 1.5.
- [ ] **2.5 Hooks de pre-commit.** ruff y mypy antes de cada commit.
- [ ] **2.6 CI.** Workflow de GitHub Actions que corre lint, tipos y pruebas.
- [ ] **2.7 Proteger la rama `main`.**

**Criterio de cierre:** el repositorio existe en GitHub, todos sus commits tienen como único autor al propietario y el CI corre en verde.

### Fase 3: Proyecto base, entornos y Docker

**Estado:** ⬜ Pendiente

**Objetivo:** un proyecto Django que arranca en `dev` y en `test` con bases separadas, se niega a arrancar si se mezclan y crea su estructura con migraciones en SQL.

- [ ] **3.1 Proyecto Django.** Dependencias fijadas, `config/settings/base.py`, `dev.py` y `test.py` elegidos por `COMPANION_ENV`, y `config/celery.py`. Sin las aplicaciones de Django que crean tablas propias.
- [ ] **3.2 Guarda contra mezclas.** La API no arranca si la base no termina en `_dev` o `_test` según el entorno activo. Con una prueba que lo demuestra.
- [ ] **3.3 Archivo único de rutas.** `config/urls.py` con un solo router y una lista legible de viewsets, más una prueba o regla de CI que falla si aparece un `urls.py` dentro de `modules/`.
- [ ] **3.4 Docker Compose por entorno.** En `docker/`: PostgreSQL con `wal_level=logical`, la base de operación del entorno y sus tres usuarios (supervisor, lectura y actualización, solo lectura) con contraseñas tomadas de variables de entorno; Redis; el servicio de PowerSync con su almacenamiento propio; y la API. Leer la documentación oficial de PowerSync para configurar el servicio.
- [ ] **3.5 Migraciones en SQL.** `db/migrations/` con archivos numerados y su reversa, y el comando que los aplica con el usuario supervisor y los registra en `sis_migracion`. Primera migración: los cuatro esquemas, los permisos de cada usuario y `cat_estatus`.
- [ ] **3.6 Prueba de concepto de la base.** Demostrar, antes de construir sobre ello: tablas en varios esquemas leídas por Django, base temporal de pytest creada con las migraciones en SQL, aislamiento entre negocios, rechazo de `DELETE` a la conexión de la API y replicación de PowerSync de una tabla fuera de `public` cuya llave no se llama `id`.
- [ ] **3.7 Makefile.** `make up ENV=dev|test`, `migrate`, `test` y `lint`.
- [ ] **3.8 Pruebas con base temporal.** pytest crea y borra su propia base, sin tocar `dev` ni `test`.
- [ ] **3.9 Esquema OpenAPI.** Publicado con drf-spectacular.
- [ ] **3.10 Variables de Mitsu Asistente.** En los `.env.*.example`, vacías: Mitsu Asistente todavía no tiene instancias por entorno (ver la pregunta 2).
- [ ] **3.11 Carpeta `docs/`.** Estructura para ADRs, contrato OpenAPI y glosario.

**Criterio de cierre:** `make up ENV=dev` y `make up ENV=test` levantan cada uno su PostgreSQL, Redis, PowerSync y API con bases separadas; la prueba de la guarda y la prueba de concepto pasan; ruff, mypy estricto y pytest en verde.

### Fase 4: Capa `common` y esqueleto de módulos

**Estado:** ⬜ Pendiente

**Objetivo:** las piezas base sobre las que se apoya todo módulo, y las dieciséis carpetas de módulo con la misma forma.

- [ ] **4.1 Modelos base.** `BaseModel` con las columnas comunes (llave UUIDv7, estatus, `version` y los cuatro campos de auditoría) y `TenantModel`, que agrega el negocio. Las consultas devuelven solo lo activo de forma predeterminada, y "borrar" es inactivar.
- [ ] **4.2 Disparadores de auditoría.** En SQL: uno llena los campos de auditoría y `version`, y otro escribe `aud_bitacora` con el usuario, la dirección IP y el antes y después. La API le pasa a la base quién opera con variables de sesión.
- [ ] **4.3 Aislamiento entre negocios.** Row-Level Security en cada tabla con negocio. El negocio sale del token, nunca de lo que envía el cliente.
- [ ] **4.4 Permisos.** `HasModulePermission` con el formato `modulo.recurso.accion` y el comando `sync_permissions`, que carga a la base los permisos declarados por cada módulo.
- [ ] **4.5 Servicios y eventos.** `BaseService` (abre la transacción y publica eventos) y los eventos pendientes en `common/events.py`.
- [ ] **4.6 Serializadores y viewsets.** `BaseSerializer` y `ResourceViewSet` con CRUD, paginación, filtros, permisos por acción, inactivación en lugar de borrado e `Idempotency-Key` en las creaciones.
- [ ] **4.7 Utilidades de prueba.** Fábricas y fixtures base en `common/testing.py`.
- [ ] **4.8 Esqueleto de los dieciséis módulos.** Cada uno con `apps.py`, `permissions.py` con sus claves y `models.py` con un docstring de lo que contendrá.
- [ ] **4.9 Mínimo de `org` y `audit`.** Negocios, sucursales, propiedades del sistema y la consulta de la bitácora.
- [ ] **4.10 Fronteras entre módulos.** Verificación automática de que un módulo no importa los modelos de otro.
- [ ] **4.11 Correspondencia con la base.** Prueba que compara cada modelo contra la tabla real y falla si no coinciden.
- [ ] **4.12 Pruebas de cada pieza genérica.**

**Criterio de cierre:** las pruebas de `common` pasan, incluidas las que demuestran a nivel de base de datos el aislamiento entre negocios, la escritura de la bitácora y el rechazo de un `DELETE`; las migraciones corren en limpio.

### Fase 5: `iam` y autenticación

**Estado:** ⬜ Pendiente

**Objetivo:** inicio de sesión con Google vía Firebase, tokens propios de Mitsu, roles y permisos, invitaciones, dispositivos y PIN de cajeros.

- [ ] **5.1 Modelos.** Sobre las tablas `sis_usuario`, `sis_usuario_negocio`, `sis_usuario_sucursal`, `sis_identidad`, `sis_invitacion`, `sis_dispositivo`, `sis_sesion`, `sis_permiso`, `sis_rol`, `sis_rol_permiso` y `sis_pin_usuario`.
- [ ] **5.2 Roles iniciales.** Cada negocio nace con los seis roles de la serie de permisos de `docs/erd.md`. Un usuario recibe un solo rol al darlo de alta.
- [ ] **5.3 Intercambio de token.** `POST /auth/exchange` verifica el ID token de Firebase y devuelve un access token propio de vida corta, un refresh token y un resumen de permisos. Las llamadas siguientes usan el token de Mitsu, nunca el de Firebase.
- [ ] **5.4 Invitaciones y alta de negocios.** Se entra a un negocio solo por invitación. Registrarse sin invitación crea un negocio nuevo y esa persona queda como propietaria. No se vinculan cuentas por correo si Firebase no lo marca como verificado.
- [ ] **5.5 Dispositivos y PIN de cajeros.** Los cajeros entran con un PIN (hash con argon2) en un dispositivo ya enrolado por un administrador. El PIN solo vale en ese dispositivo.
- [ ] **5.6 Revocación.** Revocar un usuario o un dispositivo (inactivarlo) surte efecto en cuanto se reconecte.
- [ ] **5.7 Pruebas con el emulador de Firebase Auth.** Sin tocar un proyecto real.
- [ ] **5.8 ADR: modelo de permisos.**
- [ ] **5.9 ADR: login con Google por plataforma** (Android, web y Tauri).

**Criterio de cierre:** el flujo completo de `/auth/exchange` pasa contra el emulador; pruebas de invitación, correo no verificado, PIN por dispositivo y revocación en verde.

### Fase 6: `catalog`, módulo de referencia

**Estado:** ⬜ Pendiente

**Objetivo:** el módulo que sirve de plantilla para todos los demás.

- [ ] **6.1 Modelos.** Categoría, impuesto, producto, impuestos del producto y variante, sobre las tablas del esqueleto de `docs/erd.md`.
- [ ] **6.2 Servicios.** Reglas de negocio y API pública del módulo en `services.py`.
- [ ] **6.3 Viewsets declarativos.** Heredan de `ResourceViewSet` y solo declaran `queryset`, `serializer_class`, `permission_module`, filtros, búsqueda y orden. Si pasan de unas quince líneas, la lógica va a un servicio o sube a `common`. Se registran en `config/urls.py`.
- [ ] **6.4 Permisos, bitácora e inactivación.** Permisos `catalogo.<recurso>.<acción>` cargados con `sync_permissions`.
- [ ] **6.5 Pruebas de permisos** por acción.
- [ ] **6.6 Pruebas de aislamiento entre negocios.** Un negocio no puede leer ni escribir datos de otro, por API y a nivel de base de datos.
- [ ] **6.7 Contrato OpenAPI** actualizado con los endpoints de `catalog`, listo para que companion-app genere sus tipos.

**Criterio de cierre:** CRUD completo con permisos, bitácora e inactivación probado; ningún viewset del módulo contiene lógica propia; el contrato OpenAPI se publica.

### Fase 7: `customers` y `sales`: la venta mínima

**Estado:** ⬜ Pendiente

**Objetivo:** registrar una venta real, lo necesario para que el envío del ticket funcione de punta a punta. Por decisión del propietario del 2026-12-13, estos dos módulos sí se desarrollan.

- [ ] **7.1 Clientes.** `ope_cliente` con su teléfono y su consentimiento para recibir tickets por WhatsApp. CRUD con las piezas de `common`.
- [ ] **7.2 Formas de pago.** `ope_metodo_pago`.
- [ ] **7.3 Venta.** `ope_venta` con sus partidas, el desglose de impuestos y sus pagos, creada por un servicio en una sola transacción. Calcula los totales con los impuestos del catálogo y guarda la foto de precios.
- [ ] **7.4 Folio.** Serie del dispositivo más consecutivo, único por negocio.
- [ ] **7.5 Evento.** Completar una venta escribe `venta.completada` en los eventos pendientes, en la misma transacción.
- [ ] **7.6 Cancelación.** Cambia el estado de la venta; no borra ni edita partidas.
- [ ] **7.7 Permisos y pruebas,** incluidas las de permisos y las de aislamiento entre negocios.

Fuera de esta fase: descontar inventario, turnos de caja, devoluciones y descuentos. Llegan con sus módulos.

**Criterio de cierre:** una prueba crea una venta con dos partidas e impuestos, verifica sus totales y encuentra el evento `venta.completada` pendiente de publicar.

### Fase 8: `sync` y PowerSync

**Estado:** ⬜ Pendiente

**Objetivo:** que el catálogo baje a los dispositivos y que las escrituras offline suban por la API con las mismas reglas.

- [ ] **8.1 Leer la documentación oficial de PowerSync.** Reglas de sincronización, verificación del JWT y cómo publicar la clave. No se inventa su contrato.
- [ ] **8.2 Reglas de sincronización del catálogo.** En `powersync/`, por entorno, con el alcance definido en `docs/erd.md`. PowerSync se conecta con el usuario de solo lectura.
- [ ] **8.3 Token de sincronización.** `/sync/token` emite el JWT que PowerSync valida, con el usuario, el negocio, sus sucursales y expiración corta.
- [ ] **8.4 Subida de operaciones.** `POST /sync/upload` recibe la cola del cliente. Cada operación lleva `Idempotency-Key` y reenviarla no duplica nada. Se aplica a través del `services.py` del módulo correspondiente, con las mismas reglas y permisos que la API normal, nunca con SQL directo. La respuesta indica por operación si fue aceptada o rechazada, y el motivo.
- [ ] **8.5 Política de conflictos.** En catálogo y precios gana el servidor según `version` y se informa del cambio descartado. Ventas y movimientos de inventario son de solo agregar. Una venta offline que deja la existencia en negativo se acepta y se marca la discrepancia; nunca se bloquea al cajero.
- [ ] **8.6 Pruebas.** Idempotencia, rechazo por permisos, conflicto de versión y aislamiento entre negocios.

**Criterio de cierre:** PowerSync replica el catálogo desde PostgreSQL en ambos entornos; las pruebas de `/sync/upload` y `/sync/token` pasan.

### Fase 9: `messaging`, tickets por WhatsApp

**Estado:** ⬜ Pendiente

**Objetivo:** que completar una venta genere el envío de su ticket, sin que la venta espere ni falle por ello. Por ahora el ticket sale de una cuenta personal de WhatsApp que cada negocio vincula desde la app.

- [ ] **9.1 Modelos.** Sobre `ope_cuenta_whatsapp`, `ope_plantilla_ticket` y `ope_envio_ticket`.
- [ ] **9.2 Gateway.** Interfaz `WhatsAppGateway` con el método `send_ticket`, elegida por configuración, y `LoggingGateway` funcionando para desarrollo y pruebas.
- [ ] **9.3 Evento y tarea.** Una tarea de Celery consume `venta.completada`, lee la venta y el cliente por los servicios de sus módulos, renderiza la plantilla y llama al gateway.
- [ ] **9.4 Plantilla y vista previa.** Variables `{{folio}}`, `{{total}}`, `{{cliente}}`, `{{sucursal}}`, `{{fecha}}`, `{{items}}` y un enlace al ticket, con un endpoint de vista previa.
- [ ] **9.5 Idempotencia y reintentos.** Un envío por venta y versión de plantilla. Reintentos con espera creciente y un tope.
- [ ] **9.6 Consentimiento y consumo.** Solo se envía si el cliente tiene teléfono y aceptó recibir tickets. Cada envío se registra para medir el uso y poder limitarlo por plan.
- [ ] **9.7 Permisos.** `mensajeria.cuenta_whatsapp.configurar`, `mensajeria.plantilla.editar`, `mensajeria.ticket.enviar` y `mensajeria.envio.ver`.
- [ ] **9.8 Plan de cambios al proyecto de WhatsApp.** Leer su código y proponer al propietario, antes de tocarlo, qué se le agrega para que la API pueda pedirle envíos y para que la cuenta personal se vincule desde la app. Hoy solo se usa por línea de comandos, con una sola cuenta.
- [ ] **9.9 `ExternalWhatsAppProjectGateway` y vinculación.** Según el plan aprobado en 9.8: el gateway real y los endpoints con los que la app vincula la cuenta y consulta su estado.
- [ ] **9.10 Pruebas,** incluidas las de permisos y aislamiento entre negocios.

**Criterio de cierre:** con `LoggingGateway`, una prueba demuestra que completar una venta genera un envío de ticket con estado enviado, y que reenviar el evento no lo duplica.

### Fase 10: Cierre y verificación

**Estado:** ⬜ Pendiente

**Objetivo:** comprobar, ejecutando, que cada criterio de aceptación de este repositorio se cumple.

- [ ] **10.1 Ejecutar cada criterio de aceptación** de la tabla siguiente.
- [ ] **10.2 CI en verde.**
- [ ] **10.3 README al día.** Las instrucciones para levantarlo corresponden al estado real.
- [ ] **10.4 ADR completos en `docs/`.** PowerSync en Tauri, cifrado local, login con Google por plataforma y modelo de permisos.
- [ ] **10.5 Documento de qué funcionó en cada cliente** (Android, web y Tauri).
- [ ] **10.6 Informe final** con resultados reales, riesgos y pendientes.

**Criterio de cierre:** todos los criterios marcados con evidencia, o reportados como no cumplidos con su error real.

## Criterios de aceptación

| # | Criterio | Fase | Cumplido |
|---|----------|------|----------|
| 1 | `make up ENV=dev` y `make up ENV=test` levantan cada uno su PostgreSQL, Redis, PowerSync y la API, con bases separadas | 3 | ⬜ |
| 2 | Una prueba demuestra la guarda contra mezclas: la API se niega a arrancar si la base no corresponde al entorno activo | 3 | ⬜ |
| 3 | Las migraciones corren y `catalog` ofrece CRUD completo con permisos, bitácora e inactivación | 6 | ⬜ |
| 4 | Una prueba demuestra que un negocio no puede leer ni escribir datos de otro, también con Row-Level Security | 4, 6 | ⬜ |
| 5 | Un solo archivo de rutas, y una prueba o regla de CI que falla si aparece un `urls.py` en `modules/` | 3 | ⬜ |
| 6 | Ningún viewset de módulo contiene lógica propia | 6 | ⬜ |
| 7 | El esquema OpenAPI se publica | 6 | ⬜ |
| 8 | Con `LoggingGateway`, completar una venta genera un envío de ticket con estado enviado | 9 | ⬜ |
| 9 | CI en verde y el README explica cómo levantarlo | 10 | ⬜ |
| 10 | `docs/` contiene los ADR de PowerSync en Tauri, cifrado local, login con Google por plataforma y modelo de permisos | 5, 10 | ⬜ |
| 11 | La base rechaza un `DELETE` hecho con la conexión de la API, y cada cambio queda en la bitácora con usuario y dirección IP | 4 | ⬜ |
| 12 | Toda tabla creada cumple las convenciones de nombres, verificado por una prueba contra la base real | 4 | ⬜ |

## Preguntas abiertas

1. **Cambios al proyecto de WhatsApp (subfases 9.8 y 9.9).** El propietario decidió el 2026-12-13 que, por ahora, el envío use una cuenta personal configurable desde la app. Ese proyecto hoy automatiza WhatsApp Web con una sola cuenta, se usa por línea de comandos y tiene un límite diario de mensajes. Falta definir con el propietario qué se le agrega. No bloquea `LoggingGateway`.
2. **Mitsu Asistente (subfase 3.10).** Resuelta en parte: el propietario compartió su repositorio (privado). Hoy corre en una sola máquina y no tiene instancias por entorno, así que sus variables quedan vacías. Lo que espera de esta API, cuando se conecte: productos (SKU único, nombre, categoría, precio, si incluye impuesto, si es servicio, si está activo), existencias por almacén con su fecha de corte y tarifas de servicios, todo en solo lectura y con un token de servicio. El modelo ya lo cubre; el endpoint no es parte del esqueleto.
3. **Firebase (Fase 5).** Resuelta: `test` usa el mismo proyecto de Firebase que companero-rol y `dev` usa el emulador. Falta, al llegar a la app, que el propietario registre la aplicación de Android en ese proyecto.

Resueltas el 2026-12-13: ventas y clientes sí se desarrollan (Fase 7); solo Android por ahora; repositorios públicos y sin licencia.

## Lo que no se debe hacer

- No implementar los módulos que no tienen fase propia más allá de su esqueleto.
- No tocar `mitsu_asistente` ni su código.
- No modificar el proyecto de WhatsApp sin un plan aprobado por el propietario (subfase 9.8).
- No trabajar nada del DWH: está en pausa hasta que companion-api y companion-app estén completos.
- No borrar registros ni dar permiso de `DELETE` a la conexión de la API.
- No crear índices, ni tablas o columnas en inglés.
- No agregar una dependencia sin decir por qué se necesita.
- No reportar éxito sin haber corrido las pruebas. Si algo falla, se reporta con el error real.
- No agregar facturación electrónica, CFDI ni integración con un PAC.
- No crear scripts ni infraestructura de despliegue.
- No poner a ninguna IA como autora o coautora de un commit.

## Bitácora

Una línea por sesión de trabajo: fecha, fase y qué cambió.

- 2026-12-13 · Preparación · Se creó este tablero con 9 fases y sus subfases.
- 2026-12-13 · Fase 1 · Primer borrador de `docs/convenciones-bd.md` y `docs/erd.md`: 67 tablas en tres esquemas propuestos, con nombres en inglés.
- 2026-12-13 · Fases 1 y 2 · El propietario dictó las reglas de la base (todo en español, esquema `cat`, llaves `_pk` y `_fk` con restricción nombrada, normalización, cuatro campos de auditoría, bitácora con dirección IP, tres usuarios de base de datos, nunca borrar, sin índices). Se rehicieron los dos documentos: 112 tablas en cuatro esquemas, 55 en el esqueleto. Se agregó la Fase 7 (venta mínima y clientes) y el tablero pasó a 10 fases. Los commits usan el formato `ADD:`, `MOD:`, `FIX:`, `UPD:`, `DOC:`. Se inició el repositorio local con su primer commit; falta publicarlo en GitHub.
