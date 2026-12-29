# companion-api

## Sincronización al recibir cada prompt

**Google Drive:** por instrucción del propietario del 13-dic-2026, no subir, actualizar ni sincronizar archivos en Drive sin su permiso explícito para la operación concreta. Esta condición incluye el README y prevalece sobre cualquier sincronización automática indicada anteriormente. La descarga de cambios desde Git no autoriza publicaciones en Drive.

Por instrucción del propietario del 13-dic-2026, antes de atender cada nuevo prompt se debe comprobar la rama, el remoto y el estado de Git, y descargar los cambios del remoto configurado con `git fetch`. Si hay cambios remotos pendientes, integrarlos con `git pull --ff-only` únicamente cuando el árbol de trabajo esté limpio y la rama permita avance directo. Si hay cambios locales, divergencia, conflictos o falta de acceso, conservar el trabajo, informar del impedimento y no forzar la integración. Después, releer el README vigente. Esta regla no autoriza commits, push, stash automático, cambios de rama, despliegues ni reinicios de servicios.

API de COMPANION Mitsu: sistema de inventarios y punto de venta multi-tenant que opera sin internet. Python, Django y Django REST Framework sobre PostgreSQL. Aquí viven la API, los permisos, la auditoría, el cifrado, la sincronización con PowerSync, el módulo de tickets por WhatsApp, las migraciones de la base en `migraciones/` y la documentación en `docs/`. Por decisión del propietario del 2026-12-13, el entorno local usa temporalmente **PostgreSQL portátil, sin Docker**.

Este README es el **tablero del repositorio**: fases, subfases y su estado. El objetivo es el **sistema completo y funcional**, no un esqueleto. Se construye por fases: primero los cimientos y un módulo de referencia, después todos los demás.

## Cómo levantarlo

Requisitos: [uv](https://docs.astral.sh/uv/), PostgreSQL 18 (con Docker o instalado) y `make`.

```bash
cp .env.dev.example .env.dev   # y llena sus valores; el archivo explica cómo generar cada secreto
make instalar                  # entorno de Python y hooks de pre-commit
make up                        # PostgreSQL y Redis con Docker (omítelo si ya tienes un PostgreSQL 18 local)
make migrate                   # crea la base, aplica migraciones/ y carga los permisos
make run                       # API en http://localhost:8000/api/v1/
```

`make check` corre lint, tipos y pruebas. `make openapi` regenera el contrato en `docs/openapi.yaml`. El plan técnico está en [docs/plan-tecnico.md](docs/plan-tecnico.md).

## Entorno local en este equipo (PostgreSQL portátil, sin Docker)

Puesto en marcha el 2026-12-18, con el proyecto Django y las migraciones 0001 a 0006.

- **Base:** PostgreSQL **19.0 portátil** en `%LOCALAPPDATA%\COMPANION\PostgreSQL\19.0`, sin servicio de Windows ni Docker. Escucha solo en `127.0.0.1:5434`, autentica con SCRAM y usa UTF-8 y UTC-6. El tablero pide PostgreSQL 18; esta instancia es 19.0 y las 308 pruebas pasan con ella. No arranca sola con Windows: se controla desde la raíz del repositorio con `scripts\postgresql_portatil.ps1 -Accion iniciar` (también `estado`, `detener` y `consola`).
- **Usuarios:** los mismos que en Docker y en el CI. `companion_supervisor` (superusuario, para `dbsetup`, `dbmigrate` y pytest), y `companion_escritura` y `companion_lectura`, que creó `dbsetup`. Los usuarios `*_dev` de la preparación inicial siguen en la instancia, pero el proyecto ya no los usa.
- **Migraciones:** 0001 a 0006 aplicadas y permisos cargados.
- **`.env.dev`:** con las variables `COMPANION_*`, los secretos generados en el equipo y el emulador de Firebase (`demo-companion`, `127.0.0.1:9099`). La configuración anterior quedó en `.env.dev.anterior`. **La llave maestra de `.env.dev` está respaldada en el disco USB externo, en `E:\Respaldos\COMPANION\llave-maestra-companion-dev.txt`:** sin ella, los datos cifrados no se recuperan.
- **Puerto 8010, no 8000:** en este equipo, MITSU de producción ya escucha en `127.0.0.1:8000`. En Windows un segundo `runserver` puede registrarse en el mismo puerto y quedarse con peticiones de MITSU, así que **COMPANION nunca debe arrancarse en el 8000**. La app apunta a `http://localhost:8010` en su `.env.dev`.
- **Python 3.14** en `.venv` (con `uv sync`). Windows usa la página de códigos 936: con `PYTHONUTF8=1` las salidas con acentos se leen bien y pasan las 308 pruebas; sin esa variable falla una prueba de `tests/test_guard.py` por la codificación.
- **Sin `make`:** cada receta del `Makefile` se corre a mano. Desde la raíz, en PowerShell:

```powershell
.\scripts\postgresql_portatil.ps1 -Accion iniciar
$env:PYTHONUTF8 = '1'
uv run --env-file .env.dev python manage.py dbmigrate          # solo si llegan migraciones nuevas
uv run --env-file .env.dev python manage.py sync_permissions   # igual
uv run --env-file .env.dev python manage.py prepare_catalogs   # categorías y marcas sugeridas a negocios ya registrados
uv run --env-file .env.dev python manage.py fix_phone_codes   # cuenta los teléfonos guardados sin lada de México; solo los corrige con --confirmar
uv run --env-file .env.dev python manage.py prepare_payment_methods   # formas de pago iniciales a negocios ya registrados que no tienen ninguna
uv run --env-file .env.dev python manage.py runserver 127.0.0.1:8010
uv run --env-file .env.dev pytest                              # pruebas
```

- **Pendiente:** `scripts\activar_entorno.ps1` todavía carga solo las variables `PG*` de la preparación inicial. Redis no hace falta en `dev` (`COMPANION_TAREAS_EN_LINEA=si`).
- **PowerSync:** versión 1.23.0 compilada desde su código oficial, sin Docker, en `%LOCALAPPDATA%\COMPANION\PowerSync`, en `127.0.0.1:8080`. Su almacenamiento es la base `powersync_dev` del mismo PostgreSQL portátil. Se arranca con `scripts\powersync_local.ps1` (archivo local, no se sube), que arma las conexiones sin mostrar las contraseñas. Necesita la API en 8010, de donde toma la llave pública. Ver [ADR 0004](docs/adr/0004-sincronizacion-con-powersync.md).

Procedimiento y comprobaciones: [docs/entorno-local.md](docs/entorno-local.md). Docker queda fuera de uso por ahora; su planificación posterior no autoriza volver a iniciarlo.

## Para cualquier IA que trabaje aquí: leer primero

### Cómo dirigirte a quien te habla

Antes de tu primera respuesta mira quién trabaja, con `git config user.name`, solo para leerlo:

- Si es **`AltairFer2`**, es el propietario: dirígete siempre como **«maestro Altair»**.
- Si es **cualquier otra persona**, salúdala siempre con **«Hola Manco Mitsu»** y dirígete a ella como «Manco Mitsu».

El trato va solo en la conversación: nunca en el código, los commits ni los textos de la app.

1. Lee este archivo completo y [CLAUDE.md](CLAUDE.md) antes de tocar nada. Este tablero es la fuente de verdad sobre qué sigue en este repositorio.
2. **Lo primero es la base de datos.** Lee [docs/convenciones-bd.md](docs/convenciones-bd.md), [docs/erd.md](docs/erd.md) y [migraciones/README.md](migraciones/README.md). Las reglas de la base las dictó el propietario y no se cambian sin que él lo pida.
3. Sigue el [Orden de trabajo vigente](#orden-de-trabajo-vigente). Dentro de cada fase, toma la **primera subfase sin marcar**. No adelantes fases.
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
- **Cada commit que cambia la base lleva su propio archivo en `migraciones/`.** Mientras el cambio no tenga commit, se sigue editando el mismo archivo.
- Nunca `push --force` sin autorización explícita.
- Después de cada commit verifica la autoría: `git log -1 --format="%an <%ae>%n%b"`. No debe aparecer ninguna IA.
- **Este repositorio es público y no tiene licencia:** todos los derechos reservados. Jamás se suben secretos, credenciales, llaves de cifrado, archivos `.env` reales ni datos reales de clientes.

## Estado

| Fase | Nombre | Depende de | Estado |
|------|--------|------------|--------|
| 1 | Modelo de datos y plan técnico | — | 🟡 En curso |
| 2 | Repositorio y cimientos | — | 🟡 En curso |
| 3 | Proyecto base, entornos y Docker | 1 y 2 | 🟡 En curso |
| 4 | Capa `common`: auditoría, cifrado y módulos | 3 | ✅ Completada |
| 5 | `iam` y autenticación | 4 | 🟡 En curso |
| 6 | `catalog`, módulo de referencia | 5 | ✅ Completada |
| 7 | `customers` y `sales`: la venta | 6 | ✅ Completada |
| 8 | `sync` y PowerSync | 6 | ✅ Completada |
| 9 | `messaging`, tickets por WhatsApp | 7 | 🟡 En curso |
| 10 | Catálogo completo | 8 | ⬜ Pendiente |
| 11 | `inventory` | 10 | ⬜ Pendiente |
| 12 | `cash` y venta completa | 11 | ⬜ Pendiente |
| 13 | `quotes_orders` | 12 | ⬜ Pendiente |
| 14 | `purchasing` | 11 | ⬜ Pendiente |
| 15 | `employees`, `commissions` y `finance` | 12 y 14 | ⬜ Pendiente |
| 16 | `subscriptions`: planes y consumo | 9 | ⬜ Pendiente |
| 17 | Reportes de operación | 15 | ⬜ Pendiente |
| 18 | Consulta para Mitsu Asistente | 11 | ⬜ Pendiente |
| 19 | Cierre y verificación | 1 a 18 y 20 a 22 | ⬜ Pendiente |
| 20 | `iam`: acceso por el servidor, contraseña y registro de usuarios | 5 y las correcciones críticas y altas de la 22 | ⬜ Pendiente |
| 21 | Servidores propios | 20 | ⬜ Pendiente |
| 22 | Correcciones de la auditoría | — | ⬜ Pendiente. **Es lo primero** |

### Orden de trabajo vigente

Fijado el 2026-12-29. Manda sobre el número de las fases.

| Paso | companion-api | companion-app | Al terminar |
|------|---------------|---------------|-------------|
| 1 | Fase 22, correcciones críticas y altas | Fase 21, correcciones críticas y altas | Nadie toma permisos que no tiene y los importes y abonos se guardan bien |
| 2 | Fase 20, acceso por el servidor: primero correo y contraseña, luego Google con código | Fase 19 | Se entra sin que el dispositivo hable con Firebase |
| 3 | Fase 21, etapa 1: servidor en red local | Fase 20 | Un APK que funciona en el mismo Wi-Fi, sin VPN |
| 4 | Fase 22, correcciones medias y formas de pago | Fase 21, el resto | |
| 5 | Fases 11 y 12, inventario y caja (antes, lo que necesiten de la 10) | Fases 11 y 12 | Lo que una tienda pide el primer día |
| 6 | Las demás fases, por número. La etapa 2 de la 21 va justo antes del arranque, y la 19 al final | Las demás, por número. La 18 al final | |

## Decisiones fijas de este repositorio

- Python estable más reciente compatible con Django LTS, DRF, drf-spectacular, django-filter, psycopg 3, Celery con Redis, pytest-django, factory-boy, ruff y mypy con django-stubs. Dependencias con uv y `pyproject.toml`, versiones fijadas.
- Un solo archivo de rutas, `config/urls.py`. Ningún módulo tiene su propio `urls.py`.
- **La base de datos sigue las reglas del propietario** ([docs/convenciones-bd.md](docs/convenciones-bd.md)): todo en español y en minúsculas, cuatro esquemas (`cat`, `sis`, `ope`, `aud`), tablas `<esquema>_<tabla>`, llaves `id_<tabla>_pk` e `id_<tabla>_fk` con restricción nombrada, normalizada, cuatro campos de auditoría en cada tabla, bitácora con usuario y dirección IP, nunca se borra (estatus activo o inactivo) y sin índices hasta el millón de registros.
- **La estructura de la base se escribe en SQL**, en `migraciones/`, con un archivo numerado por commit. Django solo lee y escribe tablas que ya existen: no se usan sus migraciones automáticas.
- **Tres usuarios de base de datos:** supervisor (migraciones y mantenimiento), lectura y actualización (la API) y solo lectura (PowerSync). El sistema se conecta únicamente con los dos últimos. Todo por variables de entorno.
- **La hora de los servidores es siempre UTC-6**, fija: base, API y tareas.
- **La información sensible se cifra dos veces:** con la llave maestra de la variable de entorno `COMPANION_LLAVE_MAESTRA`, que nunca cambia, y con una llave que rota y vive en `sis_llave_cifrado`. La rotación descifra todo y lo vuelve a cifrar.
- **La bitácora guarda un registro del antes y otro del después.** La API los entrega juntos, como uno solo.
- **Código en inglés, base en español.** Cada modelo declara su tabla y sus columnas en español. README, documentación y comentarios en español.
- Un módulo nunca importa los modelos de otro: se comunican por las funciones públicas de su `services.py` o por eventos de dominio.
- Permisos con un solo formato, `modulo.recurso.accion`, con las claves en español como se guardan en la base. Ejemplo: `catalogo.producto.inactivar`. No existe la acción "borrar".
- Un usuario tiene **un solo rol por negocio**, que se elige al darlo de alta.
- Firebase solo para identidad. La autorización vive aquí, nunca en custom claims.
- Sin facturación electrónica, CFDI ni PAC. Los impuestos se manejan en el catálogo para calcular el total del ticket.
- **Los servidores son PC propias, una principal y una de respaldo, y la app llega a ellas con HTTPS, nunca por una VPN** (decisión del propietario del 2026-12-29, Fase 21). Por ahora, solo en red local.
- **El servidor inicia la sesión con Firebase y Google, no el dispositivo** (decisión del propietario del 2026-12-29, Fase 20).
- **Decisiones del propietario del 2026-12-29 sobre la auditoría** (se aplican en la Fase 22):
  - **Formas de pago:** un catálogo fijo con las claves del SAT. El negocio solo activa o desactiva. Es solo el catálogo: sigue sin haber facturación, CFDI, RFC del cliente ni PAC.
  - **Tope de descuento por rol:** Cajero 0 %, Gerente 20 %, Administrador y Propietario sin tope. Los demás roles no descuentan. El descuento VIP lo autoriza quien lo configura en el cliente, así que no cuenta para el tope de quien cobra.
  - **Venta ya cobrada sin conexión** que dejó de cumplir una regla: se acepta siempre y queda marcada para revisión.
  - **Costos:** solo los ven Propietario, Administrador y Gerente.
  - **Historial en cada equipo:** bajan las ventas de los últimos 90 días. Lo anterior se consulta con conexión.
- Sin scripts ni infraestructura de despliegue, salvo los de la Fase 21.
- **Experiencia según el giro y la complejidad del negocio** (principio del propietario del 2026-12-22, [UX-01](https://github.com/AltairFer2/companion-app/blob/main/docs/requisitos/ux-01-experiencia-por-giro.md)). La API aporta giros, sugerencias y propiedades del negocio con los mecanismos que ya tiene. El giro orienta: no limita lo que se puede registrar, no cambia reglas monetarias ni permisos, y cambiarlo no altera datos.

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
│   ├── encryption.py        # cifrado en dos capas, huellas y rotación de llaves
│   ├── events.py            # eventos de dominio pendientes de publicar
│   └── testing.py           # fábricas y fixtures base
├── modules/<modulo>/        # apps.py, models.py, serializers.py, viewsets.py,
│                            # services.py, permissions.py, tests/
├── migraciones/             # estructura de la base en SQL: un archivo numerado por commit
│   └── reversa/             # el archivo que deshace cada migración
├── powersync/               # configuración y reglas de sincronización, por entorno
├── docker/                  # Docker Compose del entorno local
├── docs/                    # modelo de datos, ADRs, contrato OpenAPI, glosario
├── Makefile
└── pyproject.toml
```

Módulos de código: `iam`, `org`, `subscriptions`, `catalog`, `inventory`, `purchasing`, `sales`, `cash`, `customers`, `quotes_orders`, `employees`, `commissions`, `finance`, `messaging`, `audit`, `sync`. Los esquemas de la base no siguen a los módulos; `docs/erd.md` indica qué módulo administra cada tabla y en qué fase se crea.

## Requisitos confirmados por incorporar

Confirmados por el propietario el 2026-12-22 y **sin implementar**. Cada uno tiene una sola especificación, con sus criterios de aceptación, sus dependencias, lo que el modelo actual no cubre y sus decisiones pendientes. Una dependencia condiciona solo la parte que la necesita, no toda la fase.

| Requisito | Fase en la API | Depende de |
|-----------|----------------|------------|
| [DEV-01](docs/requisitos/dev-01-devoluciones-y-cambios.md) Devoluciones y cambios desde el móvil | 12.3 | 10.1, 10.2, 11, 12.1 y 12.2. El comprobante por WhatsApp, además, de la Fase 9 |
| [SUE-01](docs/requisitos/sue-01-sueldos.md) Control operativo de sueldos | 15.7 | 12.1, 12.2, 15.1, 15.2 y 15.3 |
| [GAS-01](docs/requisitos/gas-01-gastos-personales-y-negocio.md) Gastos personales y del negocio | 15.3, con reportes en la 17.8 | 12.1 y 12.2, y definir antes permisos, titularidad y sincronización |
| [UX-01](https://github.com/AltairFer2/companion-app/blob/main/docs/requisitos/ux-01-experiencia-por-giro.md) Experiencia según el giro | 10, 11, 12, 15 y 17, sin fase propia | Lo disponible en cada fase |

## Entornos

| Recurso | dev | test |
|---------|-----|------|
| Base de operación | `companion_pos_dev`, **PostgreSQL 19.0 portátil local**, sin Docker por ahora | `companion_pos_test`, **en una PC propia** (Fase 21) |
| Servicio y almacenamiento de PowerSync | Instancia local | En la misma PC que la base |
| Firebase Auth | Emulador local | El proyecto de Firebase que el propietario ya usa en otro de sus proyectos (companero-rol) |
| Llave maestra de cifrado | La suya | La suya, distinta |

- `COMPANION_ENV` (`dev` o `test`) decide la configuración.
- Credenciales distintas por entorno, nunca compartidas ni subidas al repositorio. Cada entorno tiene sus tres usuarios de base de datos y su llave maestra.
- **Mientras no exista el servidor propio (Fase 21), `test` no se levanta.** Todo se prueba en `dev` y con la base temporal de pytest.
- pytest crea y borra su propia base temporal. Nunca toca las bases de `dev` ni de `test`.
- Mitsu Asistente no se levanta aquí: cada entorno se conecta a él solo por variables de entorno.
- La base del DWH queda **diferida** junto con el repositorio companion-dwh.

## Fases y subfases

### Fase 1: Modelo de datos y plan técnico

**Estado:** 🟡 En curso. Tercera versión entregada el 2026-12-13. El propietario confirmó los puntos P1 a P9 y ordenó empezar a construir; falta su aprobación por escrito del modelo y del plan técnico.

**Objetivo:** revisar y aprobar la base de datos antes de construir sobre ella. El propietario puede modificarla.

- [x] **1.1 Convenciones de la base.** `docs/convenciones-bd.md`, tercera versión: las diecinueve reglas del propietario y cómo se aplican, incluidos el cifrado, la hora de los servidores y las migraciones.
- [x] **1.2 Modelo por esquema.** `docs/erd.md`, tercera versión: 116 tablas en cuatro esquemas, cada una con la fase en que se crea, y la serie de permisos.
- [x] **1.3 Datos que bajan a cada dispositivo.** Columna "Baja al dispositivo" y resumen final de `docs/erd.md`.
- [x] **1.4 Revisión con el propietario.** Confirmados el 2026-12-13: P1 a P9. El mismo día el propietario ordenó empezar las fases: N1 a N6 de `docs/convenciones-bd.md` y M1 a M6 y M8 a M12 de `docs/erd.md` quedaron aplicados con la opción recomendada. Siguen abiertos a cambio si él lo pide.
- [x] **1.5 Plan técnico.** En [docs/plan-tecnico.md](docs/plan-tecnico.md). Versiones fijadas (Python, Django LTS, PostgreSQL); el comando que aplica las migraciones en SQL; cómo se declara cada modelo sobre su tabla y la prueba que los compara contra la base; cómo se generan las llaves UUIDv7 en el servidor y en los clientes; la biblioteca de cifrado y cómo captura un dispositivo sin conexión un dato sensible; cómo convive la guarda contra mezclas con la base temporal de pytest; y la propuesta de login con Google para Android, web y Tauri.
- [ ] **1.6 Aprobación.** El propietario aprueba por escrito el modelo y el plan técnico.

**Criterio de cierre:** `docs/erd.md` y `docs/convenciones-bd.md` aprobados por el propietario, y plan técnico aprobado.

### Fase 2: Repositorio y cimientos

**Estado:** 🟡 En curso

**Objetivo:** que el repositorio exista en GitHub con sus reglas, herramientas de calidad y CI.

- [x] **2.1 Repositorio local.** `git init` con la rama `main` y primer commit con el propietario como único autor (2026-12-13).
- [x] **2.2 Publicarlo en GitHub.** Repositorio **público**, sin licencia (2026-12-13).
- [x] **2.3 Archivos base.** `CLAUDE.md` con las reglas de código, de commits y de la base, `.gitignore`, `.editorconfig`, `migraciones/README.md`, `.env.dev.example` y `.env.test.example` sin secretos reales, y la sección [Cómo levantarlo](#cómo-levantarlo).
- [x] **2.4 Herramientas de Python.** `pyproject.toml` con uv, ruff, mypy estricto y pytest, con las versiones fijadas.
- [x] **2.5 Hooks de pre-commit.** ruff y mypy antes de cada commit (`.pre-commit-config.yaml`; se instalan con `make instalar`).
- [x] **2.6 CI.** Workflow de GitHub Actions que corre lint, tipos, pruebas y comprueba que el contrato OpenAPI esté al día. Escrito en `.github/workflows/ci.yml`. *Hecho:* corre en GitHub con cada publicación en `main`. Comprobado el 2026-12-22 con la corrida 51102671677, sobre `50d2b91`, que pasó «Lint», «Tipos», «Pruebas» y «Contrato OpenAPI al día»: <https://github.com/AltairFer2/companion-api/actions/runs/51102671677>.
- [ ] **2.7 Proteger la rama `main`.**

**Criterio de cierre:** el repositorio existe en GitHub, todos sus commits tienen como único autor al propietario y el CI corre en verde.

### Fase 3: Proyecto base, entornos y Docker

**Estado:** 🟡 En curso. Falta lo que depende de Docker: en el equipo de desarrollo Docker no arranca (Windows tiene apagada la "Plataforma de máquina virtual"), así que se trabajó contra un PostgreSQL 18 local.

**Objetivo:** un proyecto Django que arranca en `dev` con su base local, se niega a arrancar si se mezclan entornos y crea su estructura con migraciones en SQL.

- [x] **3.1 Proyecto Django.** Dependencias fijadas, `config/settings/base.py`, `dev.py` y `test.py` elegidos por `COMPANION_ENV`, y `config/celery.py`. Sin las aplicaciones de Django que crean tablas propias. Zona horaria fija en UTC-6.
- [x] **3.2 Guarda contra mezclas.** La API no arranca si la base no termina en `_dev` o `_test` según el entorno activo. Con una prueba que lo demuestra.
- [x] **3.3 Archivo único de rutas.** `config/urls.py` con un solo router y una lista legible de viewsets, más una prueba o regla de CI que falla si aparece un `urls.py` dentro de `modules/`.
- [ ] **3.4 Docker Compose del entorno local.** *Parcial:* `docker/docker-compose.yml` levanta PostgreSQL 18 (con `wal_level=logical` y UTC-6) y Redis, **escrito pero sin probar** porque Docker no arranca en el equipo. PowerSync se agrega en la Fase 8 y la API corre con `make run`. Descripción original: En `docker/`: PostgreSQL con `wal_level=logical` y la hora en UTC-6, la base `companion_pos_dev` y sus tres usuarios (supervisor, lectura y actualización, solo lectura) con contraseñas tomadas de variables de entorno; Redis; el servicio de PowerSync con su almacenamiento propio; y la API. Leer la documentación oficial de PowerSync para configurar el servicio.
- [x] **3.5 Migraciones en SQL.** El comando que aplica los archivos de `migraciones/` con el usuario supervisor, los registra en `sis_migracion` y sabe revertirlos. Primera migración: los cuatro esquemas, los permisos de cada usuario, `cat_estatus` y `sis_migracion`.
- [x] **3.6 Prueba de concepto de la base.** *Demostrado con pruebas:* tablas en varios esquemas leídas por Django, base temporal de pytest creada con las migraciones en SQL, aislamiento entre negocios y rechazo de `DELETE`. La replicación de PowerSync de tablas fuera de `public` con llaves `id_<tabla>_pk` se demostró en la Fase 8, sin Docker. Descripción original: Demostrar, antes de construir sobre ello: tablas en varios esquemas leídas por Django, base temporal de pytest creada con las migraciones en SQL, aislamiento entre negocios, rechazo de `DELETE` a la conexión de la API y replicación de PowerSync de una tabla fuera de `public` cuya llave no se llama `id`.
- [x] **3.7 Makefile.** `make instalar`, `up`, `migrate`, `run`, `test`, `lint`, `format`, `openapi` y `check`.
- [x] **3.8 Pruebas con base temporal.** pytest crea y borra su propia base, sin tocar `dev` ni `test`.
- [x] **3.9 Esquema OpenAPI.** Publicado con drf-spectacular en `/api/v1/schema/` y en `docs/openapi.yaml`.
- [x] **3.10 Entorno `test`.** Configuración lista para conectarse por variables de entorno a la base en la nube. Se prueba cuando esa base exista (pregunta 4).
- [x] **3.11 Variables de Mitsu Asistente.** En los `.env.*.example`, vacías: Mitsu Asistente todavía no tiene instancias por entorno.
- [x] **3.12 Carpeta `docs/`.** Estructura para ADRs, contrato OpenAPI y glosario.

**Criterio de cierre:** `make up` levanta en local PostgreSQL, Redis, PowerSync y la API; la prueba de la guarda y la prueba de concepto pasan; una prueba confirma que la base y la API trabajan en UTC-6; ruff, mypy estricto y pytest en verde.

### Fase 4: Capa `common`: auditoría, cifrado y módulos

**Estado:** ✅ Completada (2026-12-13)

**Objetivo:** las piezas base sobre las que se apoya todo módulo, y las dieciséis carpetas de módulo con la misma forma.

- [x] **4.1 Modelos base.** `BaseModel` con las columnas comunes (llave UUIDv7, estatus, `version` y los cuatro campos de auditoría) y `TenantModel`, que agrega el negocio. Las consultas devuelven solo lo activo de forma predeterminada, y "borrar" es inactivar.
- [x] **4.2 Disparadores de auditoría.** En SQL: uno llena los campos de auditoría y `version`, y otro escribe en `aud_bitacora` un registro del antes y otro del después, con el usuario y la dirección IP. La API le pasa a la base quién opera con variables de sesión.
- [x] **4.3 Aislamiento entre negocios.** Row-Level Security en cada tabla con negocio. El negocio sale del token, nunca de lo que envía el cliente.
- [x] **4.4 Cifrado en dos capas.** `common/encryption.py`: cifra con la llave maestra y después con la llave de rotación vigente, calcula la huella de búsqueda y ofrece un campo de modelo cifrado que los módulos solo declaran. Tablas `sis_llave_cifrado` y `sis_rotacion_llave`. La API no arranca si falta la llave maestra.
- [x] **4.5 Rotación automática.** Tarea diaria que revisa `dias_rotacion_llave_cifrado` y, cuando toca, crea la llave nueva, descifra y vuelve a cifrar todo por lotes, y retira la anterior. Comando para lanzarla a mano. Se reanuda si se interrumpe.
- [x] **4.6 Permisos.** `HasModulePermission` con el formato `modulo.recurso.accion` y el comando `sync_permissions`, que carga a la base los permisos declarados por cada módulo.
- [x] **4.7 Servicios y eventos.** `BaseService` (abre la transacción y publica eventos) y los eventos pendientes en `common/events.py`.
- [x] **4.8 Serializadores y viewsets.** `BaseSerializer` y `ResourceViewSet` con CRUD, paginación, filtros, permisos por acción, inactivación en lugar de borrado e `Idempotency-Key` en las creaciones.
- [x] **4.9 Utilidades de prueba.** Fábricas y fixtures base en `common/testing.py`.
- [x] **4.10 Esqueleto de los dieciséis módulos.** Cada uno con `apps.py`, `permissions.py` con sus claves y `models.py` con un docstring de lo que contendrá.
- [x] **4.11 `org` y `audit`.** Negocios, sucursales, propiedades del sistema y la consulta de la bitácora, que junta el antes y el después de cada cambio en un solo registro.
- [x] **4.12 Fronteras entre módulos.** Verificación automática de que un módulo no importa los modelos de otro.
- [x] **4.13 Correspondencia con la base.** Prueba que compara cada modelo contra la tabla real y falla si no coinciden. Otra verifica que toda columna `_cifrado` esté registrada para la rotación.
- [x] **4.14 Pruebas de cada pieza genérica.**

**Criterio de cierre:** las pruebas de `common` pasan, incluidas las que demuestran a nivel de base de datos el aislamiento entre negocios, los dos registros de la bitácora y el rechazo de un `DELETE`; una prueba cifra un dato, rota la llave y lo vuelve a leer; las migraciones corren en limpio.

### Fase 5: `iam` y autenticación

**Estado:** 🟡 En curso. Todo construido y probado; falta la prueba contra el proceso real del emulador y un inicio de sesión real desde la app.

**Objetivo:** inicio de sesión con Google vía Firebase, tokens propios de Mitsu, roles y permisos, invitaciones, dispositivos y PIN de cajeros.

- [x] **5.1 Modelos.** Sobre las tablas `sis_usuario`, `sis_usuario_negocio`, `sis_usuario_sucursal`, `sis_identidad`, `sis_invitacion`, `sis_dispositivo`, `sis_sesion`, `sis_permiso`, `sis_rol`, `sis_rol_permiso` y `sis_pin_usuario`. Los correos van cifrados.
- [x] **5.2 Roles iniciales.** Cada negocio nace con los seis roles de la serie de permisos de `docs/erd.md`. Un usuario recibe un solo rol al darlo de alta.
- [x] **5.3 Intercambio de token.** `POST /auth/exchange` verifica el ID token de Firebase y devuelve un access token propio de vida corta, un refresh token y un resumen de permisos. Las llamadas siguientes usan el token de Mitsu, nunca el de Firebase.
- [x] **5.4 Invitaciones y alta de negocios.** Se entra a un negocio solo por invitación. Registrarse sin invitación crea un negocio nuevo y esa persona queda como propietaria. No se vinculan cuentas por correo si Firebase no lo marca como verificado.
- [x] **5.5 Dispositivos y PIN de cajeros.** Los cajeros entran con un PIN (hash con argon2) en un dispositivo ya enrolado por un administrador. El PIN solo vale en ese dispositivo.
- [x] **5.6 Administración.** Endpoints para usuarios, roles con sus permisos, invitaciones, dispositivos y PIN.
- [x] **5.7 Revocación.** Revocar un usuario o un dispositivo (inactivarlo) surte efecto en cuanto se reconecte.
- [ ] **5.8 Pruebas con el emulador de Firebase Auth.** Sin tocar un proyecto real. *Parcial:* las pruebas usan tokens con el formato del emulador (sin firma) y la verificación de la firma real se prueba con una llave generada en la propia prueba. Falta correrlas contra el proceso del emulador.
- [x] **5.9 ADR: modelo de permisos.** [docs/adr/0001-modelo-de-permisos.md](docs/adr/0001-modelo-de-permisos.md).
- [x] **5.10 ADR: login con Google por plataforma** (Android, web y Tauri). [docs/adr/0002-login-con-google-por-plataforma.md](docs/adr/0002-login-con-google-por-plataforma.md).
- [x] **5.11 Sesión por cookie para el navegador.** Con el encabezado `X-Session-Transport: cookie` el token de renovación viaja en una cookie `HttpOnly`, `SameSite=Strict` y limitada a `/api/v1/auth/`; en el cuerpo va vacío. La cookie solo se lee desde un origen permitido. Android sigue recibiéndolo en el cuerpo. Desde el 2026-12-23 la credencial del dispositivo enrolado sigue la misma regla: al enrolar desde el navegador queda en una cookie por negocio, `companion_device_<id del negocio>`, y la sesión se liga sola a ese dispositivo al abrirse, renovarse o cambiar de negocio. [docs/adr/0003-sesion-por-cookie-e-imagenes.md](docs/adr/0003-sesion-por-cookie-e-imagenes.md).
- [x] **5.12 Perfil.** `PATCH /auth/me/` cambia nombre, foto o icono, portada y tema (oscuro por omisión). El resumen de la sesión los incluye, junto con el logotipo del negocio.
- [x] **5.13 Imágenes y datos del negocio.** Migración 0006. `POST /files/` guarda imágenes PNG, JPEG o WebP reconocidas por su contenido, con límite de peso; `GET /media/...` las entrega. El producto, el perfil y el negocio solo aceptan imágenes que subió el propio negocio. El negocio gana logotipo, teléfono y dirección.

**Criterio de cierre:** el flujo completo de `/auth/exchange` pasa contra el emulador; pruebas de invitación, correo no verificado, PIN por dispositivo y revocación en verde.

### Fase 6: `catalog`, módulo de referencia

**Estado:** ✅ Completada (2026-12-13)

**Objetivo:** el módulo que sirve de plantilla para todos los demás.

- [x] **6.1 Modelos.** Categoría, impuesto, producto, impuestos del producto y variante.
- [x] **6.2 Servicios.** Reglas de negocio y API pública del módulo en `services.py`.
- [x] **6.3 Viewsets declarativos.** Heredan de `ResourceViewSet` y solo declaran `queryset`, `serializer_class`, `permission_module`, filtros, búsqueda y orden. Si pasan de unas quince líneas, la lógica va a un servicio o sube a `common`. Se registran en `config/urls.py`.
- [x] **6.4 Permisos, bitácora e inactivación.** Permisos `catalogo.<recurso>.<acción>` cargados con `sync_permissions`.
- [x] **6.5 Pruebas de permisos** por acción.
- [x] **6.6 Pruebas de aislamiento entre negocios.** Un negocio no puede leer ni escribir datos de otro, por API y a nivel de base de datos.
- [x] **6.7 Contrato OpenAPI** actualizado con los endpoints de `catalog`, listo para que companion-app genere sus tipos.

**Criterio de cierre:** CRUD completo con permisos, bitácora e inactivación probado; ningún viewset del módulo contiene lógica propia; el contrato OpenAPI se publica.

### Fase 7: `customers` y `sales`: la venta

**Estado:** ✅ Completada

**Objetivo:** registrar una venta real de punta a punta. El inventario y la caja se le conectan en las fases 11 y 12.

- [x] **7.1 Clientes.** `ope_cliente` con su teléfono y su correo cifrados y su consentimiento para recibir tickets por WhatsApp. Búsqueda por nombre y por teléfono exacto.
- [x] **7.2 Formas de pago.** `ope_metodo_pago`. *(Desde el 2026-12-23 cada negocio nace con sus formas de pago iniciales, Efectivo, Tarjeta, Transferencia y Crédito, creadas en la misma transacción de su registro. Los negocios registrados antes las reciben con `prepare_payment_methods` o, como hasta ahora, la primera vez que alguien consulta `GET /payment-methods/`. En los tres casos solo se crean si el negocio no tiene ninguna, activa o inactiva: lo que el negocio inactivó no se repone ni se reactiva.)*
- [x] **7.3 Venta.** `ope_venta` con sus partidas, el desglose de impuestos y sus pagos, creada por un servicio en una sola transacción. Calcula los totales con los impuestos del catálogo y guarda la foto de precios. *(Desde el 2026-12-24, una venta cobrada sin conexión que sube por `/sync/upload/` conserva el precio que el dispositivo cobró en cada partida, `unit_price`; en `POST /sales/` el precio sigue saliendo siempre del catálogo. Si la venta trae `expected_total` y el servidor calcula otro total, se rechaza con `total_distinto` y no se registra.)*
- [x] **7.4 Folio.** Serie del dispositivo más consecutivo, único por negocio.
- [x] **7.5 Evento.** Completar una venta escribe `venta.completada` en los eventos pendientes, en la misma transacción.
- [x] **7.6 Cancelación.** Cambia el estado de la venta; no borra ni edita partidas.
- [x] **7.7 Permisos y pruebas,** incluidas las de permisos y las de aislamiento entre negocios.

**Criterio de cierre:** una prueba crea una venta con dos partidas e impuestos, verifica sus totales y encuentra el evento `venta.completada` pendiente de publicar.

### Fase 8: `sync` y PowerSync

**Estado:** ✅ Completada el 2026-12-18. Decisiones y pendientes en [ADR 0004](docs/adr/0004-sincronizacion-con-powersync.md).

**Objetivo:** que los datos bajen a los dispositivos y que las escrituras offline suban por la API con las mismas reglas.

- [x] **8.1 Leer la documentación oficial de PowerSync.** *Hecho:* documentación y código del servicio. Hallazgo que obligó a decidir: la copia inicial es `SELECT *`, así que una tabla que baja no puede guardar datos sensibles; el teléfono y el correo del cliente pasaron a `ope_cliente_contacto` y la credencial del dispositivo a `sis_dispositivo_credencial` (migración 0012). Descripción original: Reglas de sincronización, verificación del JWT y cómo publicar la clave. No se inventa su contrato.
- [x] **8.2 Reglas de sincronización.** *Hecho:* `powersync/sync-config.yaml` con Sync Streams: catálogos, el negocio (catálogo de venta, clientes sin teléfono ni correo, formas de pago, sucursales y propiedades) y las ventas de las sucursales de la persona. *Pendiente:* acotar las ventas a las recientes, que Sync Streams no admite por fecha. Descripción original: En `powersync/`, con el alcance definido en `docs/erd.md`: catálogo, clientes (sin sus datos cifrados), formas de pago y ventas recientes. PowerSync se conecta con el usuario de solo lectura.
- [x] **8.3 Token de sincronización.** *Hecho:* `POST /sync/token/` firma con Ed25519 (`COMPANION_LLAVE_SINCRONIZACION`) un token de 15 minutos con la persona, el negocio, sus sucursales y el dispositivo; `GET /sync/jwks/` publica la llave pública. Descripción original: `/sync/token` emite el JWT que PowerSync valida, con el usuario, el negocio, sus sucursales y expiración corta.
- [x] **8.4 Subida de operaciones.** *Hecho:* cada cambio pasa por el viewset de su recurso (los que declaran `syncable = True`), en su propio punto de guardado, con su llave de idempotencia y el origen `sincronizacion` en la bitácora. Descripción original: `POST /sync/upload` recibe la cola del cliente. Cada operación lleva `Idempotency-Key` y reenviarla no duplica nada. Se aplica a través del `services.py` del módulo correspondiente, con las mismas reglas y permisos que la API normal, nunca con SQL directo. La respuesta indica por operación si fue aceptada o rechazada, y el motivo.
- [x] **8.5 Política de conflictos.** *Hecho:* conflicto de `version` rechazado con `conflicto_version` y el registro como quedó; las ventas no se editan. *La discrepancia de existencia llega con el inventario de la Fase 11.* Descripción original: En catálogo y precios gana el servidor según `version` y se informa del cambio descartado. Ventas y movimientos de inventario son de solo agregar. Una venta offline que deja la existencia en negativo se acepta y se marca la discrepancia; nunca se bloquea al cajero.
- [x] **8.6 Pruebas.** *Hecho:* 19 pruebas en `modules/sync/tests`, más la comprobación en local de punta a punta con el servicio real. Descripción original: Idempotencia, rechazo por permisos, conflicto de versión y aislamiento entre negocios.

**Criterio de cierre:** PowerSync replica el catálogo desde PostgreSQL en `dev`; las pruebas de `/sync/upload` y `/sync/token` pasan.

A partir de aquí, cada módulo agrega sus tablas a las reglas de sincronización y sus operaciones a `/sync/upload` dentro de su propia fase.

### Fase 9: `messaging`, tickets por WhatsApp

**Estado:** 🟡 En curso. Bloque A implementado y validado; el Bloque B no ha empezado.

**Objetivo:** que completar una venta genere el envío de su ticket, sin que la venta espere ni falle por ello. El ticket sale de una cuenta personal de WhatsApp que cada negocio vincula desde la app.

El propietario aprobó el 2026-12-26 partir la fase en dos bloques:

- **Bloque A:** todo lo que no depende del proyecto de WhatsApp. Los envíos salen con `LoggingGateway` y quedan marcados como simulados: **no se manda ningún mensaje**.
- **Bloque B:** el gateway real y la vinculación de la cuenta (9.8 y 9.9).

**Excepción al orden de las fases.** companion-app puede construir sus subfases 7.2 (plantilla del ticket) y 7.3 (estado del envío y reenvío) en cuanto termine el Bloque A, sin esperar a que se cierre esta fase. Las que dependen de la cuenta vinculada esperan al Bloque B.

**Bloque A**

- [x] **9.1 Modelos.** Migración 0013: `ope_plantilla_ticket`, `ope_envio_ticket` y sus catálogos. El teléfono cifrado y el texto que se mandó van en `ope_envio_ticket_contenido`, que nunca baja a los dispositivos. `ope_cuenta_whatsapp` se difiere a la 9.9.
- [x] **9.2 Gateway.** Interfaz `WhatsAppGateway` con el método `send_ticket`, elegida con `COMPANION_WHATSAPP_GATEWAY`. `LoggingGateway` solo registra identificadores y marca el envío como simulado.
- [x] **9.3 Evento y tarea.** `venta.completada` deja el envío pendiente y otra tarea lo manda, sin ninguna transacción abierta mientras el gateway responde. Los datos salen de `sales.sale_ticket()` y `customers.whatsapp_contact()`.
- [x] **9.4 Plantilla y vista previa.** Cada negocio nace con una plantilla predeterminada que puede editar. Variables `{{negocio}}`, `{{sucursal}}`, `{{cliente}}`, `{{folio}}`, `{{fecha}}`, `{{items}}` y `{{total}}`. Sin enlace al ticket, por decisión del propietario.
- [x] **9.5 Idempotencia y reintentos.** Un solo envío automático por venta, aunque la plantilla cambie. Cinco intentos con espera creciente. *(El comprobante de [DEV-01](docs/requisitos/dev-01-devoluciones-y-cambios.md) necesitará ampliar esta regla; se diseña en la 12.3.)*
- [x] **9.6 Consentimiento y consumo.** El envío se omite, con su motivo, si el cliente no tiene teléfono o no aceptó recibir tickets, si la venta se canceló antes de que saliera, si pasaron más de 24 horas desde el cobro o si se alcanzó el límite diario (`limite_diario_tickets_whatsapp`). Lo omitido se puede reenviar a mano; el reenvío cuenta para el límite.
- [x] **9.7 Permisos.** `mensajeria.plantilla.ver`, `mensajeria.plantilla.editar`, `mensajeria.ticket.enviar` y `mensajeria.envio.ver`; el Cajero envía y ve los envíos. `mensajeria.cuenta_whatsapp.configurar` llega con la 9.9.
- [x] **9.10 Pruebas,** incluidas las de permisos y aislamiento entre negocios.

**Bloque B**

- [ ] **9.8 Plan de cambios al proyecto de WhatsApp.** Leer su código y proponer al propietario, antes de tocarlo, qué se le agrega para que la API pueda pedirle envíos, para que la cuenta se vincule desde la app y para que pueda enviar desde **dos cuentas personales, cada una en un navegador distinto** (pedido del propietario del 2026-12-13, a detallar con él). Hoy solo se usa por línea de comandos, con una sola cuenta.
- [ ] **9.9 `ExternalWhatsAppProjectGateway` y vinculación.** Según el plan aprobado en 9.8: `ope_cuenta_whatsapp`, el gateway real y los endpoints con los que la app vincula la cuenta y consulta su estado. Antes de activarlo hay que corregir con `fix_phone_codes` los teléfonos guardados sin lada.

**Después**

- [ ] **9.11 Tickets de crédito y abonos.** Mandar por WhatsApp los tickets de `credito.otorgado` y `credito.abono_registrado`, que hoy solo se arman en `finance`.

**Criterio de cierre del Bloque A:** con `LoggingGateway`, una prueba demuestra que completar una venta genera un envío de ticket con estado enviado, y que reenviar el evento no lo duplica. *(Cumplido: `test_completing_a_sale_sends_its_ticket_once_even_if_the_event_repeats`.)*

### Fase 10: Catálogo completo

**Estado:** ⬜ Pendiente

**Objetivo:** todo lo que le falta al catálogo para igualar a un punto de venta de mostrador.

- [ ] **10.1 Códigos de barras.** Varios por variante, incluido el de la caja con sus piezas. Búsqueda por código. *([DEV-01](docs/requisitos/dev-01-devoluciones-y-cambios.md) la usa para reconocer la variante.)*
- [ ] **10.2 Atributos y variantes.** Atributos (color, talla), sus valores y las variantes que resultan. *(Sugerencias por giro: [UX-01](https://github.com/AltairFer2/companion-app/blob/main/docs/requisitos/ux-01-experiencia-por-giro.md).)*
- [ ] **10.3 Recetas y paquetes.** Insumos de un producto.
- [ ] **10.4 Listas de precios.** Por sucursal y por cantidad mínima, con vigencia. La venta toma el precio que corresponde.
- [x] **10.5 Carga masiva.** Importar productos desde un archivo, con validación fila por fila. Hecho el 2026-12-18 con `POST /products/import/` y `POST /customers/import/` (`.xlsx` o `.csv`, columnas reconocidas por su título como las exportan Aronium, Eleventa y SICAR, vista previa sin guardar y actualización sin duplicar). **Sin comprobar** con un archivo real exportado de esos sistemas.
- [ ] **10.6 Sincronización, permisos y pruebas.**

**Criterio de cierre:** una prueba vende una variante con atributos leyendo su código de barras y aplica el precio de mayoreo de su lista.

### Fase 11: `inventory`

**Estado:** ⬜ Pendiente

**Objetivo:** existencias confiables por sucursal, con su historial.

- [ ] **11.1 Movimientos y existencias.** `ope_movimiento_inventario` (solo agregar) y el saldo en `ope_existencia`, actualizados en la misma transacción.
- [ ] **11.2 La venta descuenta inventario.** También la cancelación lo devuelve. Las recetas descuentan sus insumos.
- [ ] **11.3 Ajustes y mermas.**
- [ ] **11.4 Conteos físicos.** Borrador, captura y aplicación, que genera los ajustes.
- [ ] **11.5 Traspasos entre sucursales.** Envío y recepción.
- [ ] **11.6 Discrepancias.** La venta offline que deja la existencia en negativo se acepta y queda marcada para revisión.
- [ ] **11.7 Existencia mínima.** Alerta de existencia baja.
- [ ] **11.8 Sincronización, permisos y pruebas,** incluida una de concurrencia: dos ventas simultáneas de la misma variante.

**Criterio de cierre:** una prueba compra, vende, cuenta y traspasa una variante, y la existencia coincide con la suma de sus movimientos en cada paso.

### Fase 12: `cash` y venta completa

**Estado:** ⬜ Pendiente

**Objetivo:** el dinero de la caja cuadra, y la venta admite devoluciones, descuentos y puntos.

- [ ] **12.1 Cajas y turnos.** Apertura con fondo, corte con importe contado y diferencia. Toda venta pertenece a un turno.
- [ ] **12.2 Movimientos de caja.** Entradas y salidas de efectivo que no son venta.
- [ ] **12.3 Devoluciones.** Totales o parciales, con su reembolso y su regreso al inventario. Con cambio de producto y comprobante según [DEV-01](docs/requisitos/dev-01-devoluciones-y-cambios.md). Un artículo dañado no regresa por sí solo a la existencia vendible. Se marca al cumplir sus criterios; los casos con política pendiente no se habilitan.
- [ ] **12.4 Descuentos y promociones.** Por porcentaje o monto, a todo, a una categoría o a un producto, con vigencia.
- [ ] **12.5 Puntos de lealtad.** Se ganan al comprar y se canjean al pagar.
- [ ] **12.6 Sincronización, permisos y pruebas.**

**Criterio de cierre:** una prueba abre un turno, vende, devuelve, registra una salida de efectivo y cierra con el importe esperado correcto.

### Fase 13: `quotes_orders`

**Estado:** ⬜ Pendiente

**Objetivo:** cotizar y apartar, y convertir en venta sin capturar dos veces.

- [ ] **13.1 Cotizaciones.** Con vigencia y estados; se convierten en venta.
- [ ] **13.2 Pedidos y apartados.** Con anticipo y etiqueta libre; se cobran como venta.
- [ ] **13.3 Sincronización, permisos y pruebas.**

**Criterio de cierre:** una prueba convierte una cotización en venta y cobra un pedido con anticipo, con los totales correctos.

### Fase 14: `purchasing`

**Estado:** ⬜ Pendiente

**Objetivo:** comprar a proveedores y que la mercancía entre al inventario con su costo.

- [ ] **14.1 Proveedores.** Con sus datos de contacto cifrados.
- [ ] **14.2 Compras.** Borrador, pedida y recibida.
- [ ] **14.3 Recepción.** Genera los movimientos de inventario y actualiza el costo de la variante.
- [ ] **14.4 Sincronización, permisos y pruebas.**

**Criterio de cierre:** una prueba recibe una compra y verifica la existencia y el costo resultantes.

### Fase 15: `employees`, `commissions` y `finance`

**Estado:** ⬜ Pendiente

**Objetivo:** la administración del negocio: quién trabaja, cuánto se le debe, qué se gasta y qué se debe.

- [ ] **15.1 Empleados y puestos.** Tengan o no acceso a la app.
- [ ] **15.2 Comisiones.** Reglas, comisión generada por cada partida vendida y pago por periodo. *([SUE-01](docs/requisitos/sue-01-sueldos.md) las suma al sueldo sin pagarlas dos veces.)*
- [ ] **15.3 Gastos.** Con su categoría; si sale de la caja, genera el movimiento de caja. Separa lo personal de lo del negocio según [GAS-01](docs/requisitos/gas-01-gastos-personales-y-negocio.md): el ámbito del gasto es independiente de dónde salió el dinero.
- [ ] **15.4 Cuentas por cobrar.** El fiado: una venta a crédito abre la cuenta y los abonos la van pagando. Respeta el límite de crédito del cliente.
- [ ] **15.5 Cuentas por pagar.** La deuda con un proveedor y sus pagos.
- [ ] **15.6 Sincronización, permisos y pruebas.**
- [ ] **15.7 Sueldos.** Sueldo por periodo, anticipos, comisiones, ajustes, pagos y saldo por empleado, según [SUE-01](docs/requisitos/sue-01-sueldos.md). Sin nómina fiscal, retenciones, IMSS ni timbrado. *(Va al final para no renumerar. Se trabaja después de la 15.3 y antes de cerrar la 15.6.)*

**Criterio de cierre:** una prueba vende a crédito, registra dos abonos y deja la cuenta pagada; otra genera y paga una comisión.

### Fase 16: `subscriptions`: planes y consumo

**Estado:** ⬜ Pendiente

**Objetivo:** que cada negocio tenga un plan con límites que el sistema respeta. El cobro de la suscripción queda fuera.

- [ ] **16.1 Planes y límites.** Por métrica: tickets de WhatsApp, sucursales, usuarios y dispositivos.
- [ ] **16.2 Suscripción del negocio.** Con periodo de prueba y estados.
- [ ] **16.3 Medición del consumo** por mes.
- [ ] **16.4 Aplicación de límites.** La API rechaza con un mensaje claro lo que excede el plan. Una suscripción vencida deja al negocio en solo lectura; nunca le borra ni le oculta datos.
- [ ] **16.5 Permisos y pruebas.**

**Criterio de cierre:** una prueba agota el límite de tickets del plan y el envío siguiente se omite con su motivo.

### Fase 17: Reportes de operación

**Estado:** ⬜ Pendiente

**Objetivo:** las consultas que un negocio necesita día a día, sobre la base de operación. El análisis histórico es del DWH, que está en pausa.

- [ ] **17.1 Ventas.** Por periodo, sucursal, vendedor, producto y forma de pago; utilidad con el costo guardado en cada partida.
- [ ] **17.2 Inventario.** Existencias, existencia baja, valor del inventario y movimientos de una variante.
- [ ] **17.3 Caja.** Corte por turno.
- [ ] **17.4 Cartera.** Cuentas por cobrar y por pagar, con vencidas.
- [ ] **17.5 Exportación** a archivo.
- [ ] **17.6 Rendimiento.** Medir cada reporte con datos de volumen. Si una tabla ya pasó del millón de registros, proponer al propietario su índice; antes no se crea ninguno.
- [ ] **17.7 Permisos y pruebas.**
- [ ] **17.8 Gastos y sueldos.** Gastos personales y del negocio por separado, sin que los personales alteren el resultado operativo ([GAS-01](docs/requisitos/gas-01-gastos-personales-y-negocio.md)); saldos y pagos a empleados ([SUE-01](docs/requisitos/sue-01-sueldos.md)). *(Va al final para no renumerar. Se trabaja antes de cerrar la 17.7.)*

**Criterio de cierre:** cada reporte tiene una prueba que compara su resultado contra datos sembrados conocidos.

### Fase 18: Consulta para Mitsu Asistente

**Estado:** ⬜ Pendiente

**Objetivo:** que Mitsu Asistente pueda consultar productos, existencias y tarifas de un negocio, en solo lectura.

- [ ] **18.1 Contrato.** Leer en el repositorio de Mitsu Asistente qué espera: productos (SKU único, nombre, categoría, precio, si incluye impuesto, si es servicio, si está activo, fecha de actualización), existencias por almacén con su fecha de corte y tarifas de servicios.
- [ ] **18.2 Token de servicio.** Cómo se emite, se guarda (solo su hash) y se revoca. Si necesita una tabla nueva, primero se propone al propietario.
- [ ] **18.3 Endpoints de solo lectura,** paginados, atados al negocio del token.
- [ ] **18.4 Pruebas,** incluidas las de aislamiento entre negocios.

El código y la base de Mitsu Asistente no se tocan en esta fase. Su mejora (hoy no guarda el contexto de las conversaciones) la decide el propietario cuando esta API esté terminada.

**Criterio de cierre:** una prueba consulta productos y existencias con un token de servicio y no puede ver los de otro negocio.

### Fase 19: Cierre y verificación

**Estado:** ⬜ Pendiente

**Objetivo:** comprobar, ejecutando, que cada criterio de aceptación de este repositorio se cumple.

- [ ] **19.1 Ejecutar cada criterio de aceptación** de la tabla siguiente.
- [ ] **19.2 CI en verde.**
- [ ] **19.3 README al día.** Las instrucciones para levantarlo corresponden al estado real.
- [ ] **19.4 ADR completos en `docs/`.** PowerSync en Tauri ([ADR 0006](docs/adr/0006-powersync-en-tauri.md)), cifrado local, cifrado de la información sensible, login con Google por plataforma y modelo de permisos.
- [ ] **19.5 Documento de qué funcionó en cada cliente** (Android, web y Tauri).
- [ ] **19.6 Informe final** con resultados reales, riesgos y pendientes.

**Criterio de cierre:** todos los criterios marcados con evidencia, o reportados como no cumplidos con su error real.

### Fase 20: `iam`: acceso por el servidor, contraseña y registro de usuarios

**Estado:** ⬜ Pendiente. *(Pedida por el propietario el 2026-12-29. Lleva el número siguiente para no renumerar, pero va antes del cierre.)*

**Objetivo:** que una persona nueva se registre, y después entre, con contraseña o con Google; que por los dos caminos llegue a la misma cuenta, y que **el servidor hable con Firebase y con Google, no el dispositivo** (decisión del propietario del 2026-12-29).

Hoy es al revés: cada dispositivo consigue el token de Firebase y lo manda a `/auth/exchange/`. Por eso cada APK necesita su firma registrada en Google. La API, además, solo admite Google (`modules/iam/firebase.py`).

| Acceso | Cómo lo hace el servidor | ¿Funciona sin dominio? |
|--------|--------------------------|------------------------|
| Correo y contraseña | La app los manda a la API, que los comprueba con Firebase por su servicio web | Sí |
| Google, en red local | La API le pide a Google un código. La persona lo aprueba en la página de Google desde cualquier navegador, y Google le responde a la API | Sí |
| Google, con dominio | La API manda a la página de Google y recibe ahí mismo la respuesta | No: Google no acepta regresar a una IP ni por `http` |

- [ ] **20.1 ADR del acceso por el servidor.** Reemplaza al [ADR 0002](docs/adr/0002-login-con-google-por-plataforma.md). Firebase guarda y comprueba la contraseña: pasa por la API, que nunca la guarda ni la escribe en un registro.
- [ ] **20.2 Migración.** Alta de la contraseña en `cat_metodo_autenticacion` y `cat_proveedor_identidad`.
- [ ] **20.3 Correo y contraseña.** Solo entra un correo verificado.
- [ ] **20.4 Google con código.** El código es de un solo uso, vence y queda ligado al dispositivo que lo pidió, para que nadie apruebe el acceso de otro equipo sin saberlo.
- [ ] **20.5 Google con regreso al servidor.** Se activa cuando exista el dominio (Fase 21, etapa 2) y evita teclear el código.
- [ ] **20.6 Registro.** Alta de una persona nueva por cualquiera de los medios, que después crea su negocio o entra al que la invitó.
- [ ] **20.7 Una sola cuenta por persona.** Mismo correo por Google y por contraseña es el mismo usuario. Nadie puede quedarse con la cuenta de otro registrando antes su correo sin verificarlo.
- [ ] **20.8 Protección contra abuso.** Largo mínimo, rechazo de contraseñas filtradas, espera tras intentos fallidos y respuestas que no revelan si un correo existe. Requiere antes que el límite de intentos por IP no se pueda saltar cambiando la cabecera `X-Forwarded-For`.
- [ ] **20.9 Recuperar y cambiar la contraseña.** Al cambiarla se cierran las demás sesiones de esa persona.
- [ ] **20.10 Pruebas** de cada caso, incluidos correo sin verificar, código vencido o ajeno, cuenta revocada, vinculación, intentos repetidos y Firebase sin responder.

**Criterio de cierre:** una prueba registra a una persona con contraseña, verifica su correo, entra con contraseña y con Google, y las dos sesiones son del mismo usuario. El dispositivo no se comunica con Firebase ni con Google en ningún momento, salvo la página donde la persona aprueba el acceso.

### Fase 21: Servidores propios

**Estado:** ⬜ Pendiente. *(Pedida por el propietario el 2026-12-29. Lleva el número siguiente para no renumerar, pero va antes del cierre.)*

**Objetivo:** que la API y la sincronización vivan en PC propias y que la app llegue a ellas sin VPN y sin instalar nada más en el teléfono.

**Decidido el 2026-12-29:** el servidor principal es la PC de otra persona, que la configura con la guía de esta fase. El equipo de desarrollo actual será el de respaldo, pero solo a partir del arranque. Todavía no hay dominio: primero se trabaja en red local.

El emulador de Firebase acepta accesos sin contraseña, así que nunca corre en un servidor: ahí se usa el proyecto real de Firebase.

#### Etapa 1: red local, sin dominio

La app y el servidor están en la misma red. No se toca el módem y nada queda abierto a internet.

| Puerto | Quién lo usa | Dónde se abre |
|--------|--------------|---------------|
| 443 | La única entrada: API, sincronización, imágenes y web, con HTTPS | Firewall de Windows, solo para la red local |
| 8000 (API), 8080 (PowerSync), 5433 (PostgreSQL), 6379 (Redis) | Internos | En ningún lado: escuchan solo en `127.0.0.1` |
| 9099 (emulador de Firebase) | Solo `dev` | En ningún lado, y no se instala en un servidor |

- [ ] **21.1 Dirección fija** de la PC en su red, reservada en el módem.
- [ ] **21.2 HTTPS sin dominio.** Un certificado propio en el que solo confía la app. Las contraseñas también viajan por el Wi-Fi, así que no se manda nada sin cifrar.
- [ ] **21.3 Puerta de entrada.** Un proxy inverso en 443 que reparte a la API y a PowerSync, conserva la IP real de cada quien y limita el tamaño y la frecuencia de las peticiones.
- [ ] **21.4 Servicios de Windows.** PostgreSQL, API con un servidor apto para producción (hoy se usa el de desarrollo de Django), PowerSync y tareas arrancan solos al prender la PC, sin que nadie inicie sesión, y se levantan si se caen.
- [ ] **21.5 Instalador y guía** en `docs/`, para que otra persona configure su PC sin conocer el proyecto. Al final, una revisión automática dice qué quedó bien y qué falta. Los secretos se generan en esa PC y nunca se mandan por mensaje.
- [ ] **21.6 Respaldos.** Diarios, cifrados y fuera de esa PC, con una restauración probada. La llave maestra se guarda aparte: sin ella, un respaldo no sirve.
- [ ] **21.7 Equipo.** Disco cifrado, sin suspensión, actualizaciones fuera de horario y, de preferencia, no-break.

**Criterio de la etapa 1:** un teléfono en el mismo Wi-Fi, sin VPN, inicia sesión, vende y sincroniza contra la PC. Al reiniciarla, todo vuelve solo.

#### Etapa 2: internet y respaldo, para el arranque

**Antes de abrir cualquier puerto en el módem** se corrigen las fallas de seguridad de la Fase 22: C1, A1, A2, A5, A6 y A12.

- [ ] **21.8 Salida a internet.** Comprobar en cada PC si el proveedor da una IP pública propia, comparando la del módem con la pública. Si se comparte con otros clientes, abrir puertos no basta: hay que pedir una IP pública o usar un túnel de salida, que no instala nada en los teléfonos.
- [ ] **21.9 Dominio y certificado público,** que sigan a la PC aunque cambie la IP y se renueven solos.
- [ ] **21.10 Puertos del módem.** Solo 443, y 80 para redirigir y renovar el certificado. Una revisión desde fuera de la red comprueba que no responde ningún otro.
- [ ] **21.11 Servidor de respaldo.** Recibe una copia continua de la base. No acepta ventas hasta que el propietario lo activa, para que nunca haya dos bases distintas a la vez.
- [ ] **21.12 Vigilancia.** Un aviso cuando un servidor deja de responder, se llena el disco o falla un respaldo.

**Criterio de cierre:** un teléfono con datos móviles, sin VPN, vende y sincroniza. Desde fuera solo responden 443 y 80, el respaldo toma el lugar del principal sin perder ventas, y una base restaurada se lee completa.

### Fase 22: Correcciones de la auditoría del 2026-12-29

**Estado:** ⬜ Pendiente. *(Pedida por el propietario el 2026-12-29. Lleva el número siguiente para no renumerar, pero **es lo primero que se trabaja**.)*

**Objetivo:** corregir lo que encontró la auditoría de las fases construidas. Cada corrección lleva una prueba que falla antes del cambio y pasa después. Las claves (C1, A1, M1) son las mismas en companion-app, donde está la otra mitad de algunas.

**Críticas**

- [ ] **C1 Escalada de permisos.** Un Administrador puede ponerse el rol Propietario, crear un rol con permisos que él no tiene o poner el PIN del propietario y entrar como él. Nadie asigna ni crea un rol con permisos que no tiene, solo el propietario nombra propietarios y nadie pone el PIN de alguien con más permisos. En `modules/iam/services.py`: `MemberService`, `RoleService` y `set_pin`.
- [ ] **C3 Abono con campos opcionales vacíos.** `POST /credits/{id}/pay/` rechaza `reference` y `notes` en nulo, que es lo que manda la app: no se puede abonar sin llenarlos. Aceptar nulo y probar con el cuerpo exacto de la app.

**Altas**

- [ ] **A1 Sucursales.** `SaleViewSet` no filtra por sucursal: un gerente limitado a una ve y cancela ventas de otra. Filtrar ventas, créditos y tickets en un solo lugar común.
- [ ] **A2 Descuentos y fechas.** Cualquier cajero descuenta hasta 100 %, sube por `/sync/upload/` el precio que quiera y registra ventas con fecha de 2001 o de 2099. Aplicar el tope por rol: Cajero 0 %, Gerente 20 %, Administrador y Propietario sin tope. Validar también el rango de fechas. Una venta sin conexión con un descuento o un precio fuera de regla se acepta y se marca para revisión, como en A9.
- [ ] **A3 Abono repetido.** Dos envíos iguales con la misma `Idempotency-Key` registran dos abonos. Usar la protección que ya tienen las ventas.
- [ ] **A4 Venta a crédito liquidada.** Se puede cancelar sin devolver lo pagado; con abonos parciales sí se impide. Rechazar, o registrar la devolución en el mismo paso.
- [ ] **A5 Importación sin tope de columnas.** `_unique_columns`, en `common/imports.py`, crece al cubo: un archivo de 5 KB con 4,000 títulos repetidos ocupó 204 s de procesador. Tope de columnas y de tamaño descomprimido.
- [ ] **A6 Límite de intentos.** Se salta cambiando la cabecera `X-Forwarded-For`. Declarar los proxies de confianza (`NUM_PROXIES`) y contar en Redis, no en la memoria de cada proceso.
- [ ] **A7 Renovación simultánea.** `refresh` busca el token antes del candado y no lo vuelve a comprobar: seis renovaciones a la vez responden bien, pero solo sirve la última.
- [ ] **A8 Texto inválido.** Un emoji cortado da error 500 y no se guarda nada del lote de `/sync/upload/`. Responder 400 y apartar solo esa operación.
- [ ] **A9 Venta ya cobrada sin conexión.** Se rechaza si después se inactivó el producto o la forma de pago. Aceptarla siempre con los datos del momento del cobro, marcarla para revisión y dar una forma de consultarlas. El aislamiento entre negocios y sucursales se sigue exigiendo.
- [ ] **A10 Bajas sin salida.** Se puede inactivar la única sucursal y todas las formas de pago. Impedir la última sucursal y la última forma en efectivo.
- [ ] **A11 Cliente con saldo.** Al inactivarlo desaparece de `/credit-accounts/` aunque deba. Impedir la baja o seguir mostrándolo.
- [ ] **A12 Datos de más.** Cajero, Almacenista y Consulta reciben el costo de los productos, y `powersync/sync-config.yaml` baja ventas y clientes a cualquier rol aunque la API se los niegue. Un permiso para ver costos, solo de Propietario, Administrador y Gerente, que se respete en la API y en la sincronización, y reglas de sincronización por rol.

**Medias**

- [ ] **M1 y M2 Errores 500.** Total de venta desbordado, giro fuera de rango, CSV con carácter nulo o con una celda enorme. `common/errors.py` solo atiende `IntegrityError`.
- [ ] **M3 Formas de pago que cambian el pasado.** Cambiar el tipo o el nombre altera las ventas anteriores. Se resuelve con el catálogo del SAT.
- [ ] **M10 y M12 Límites razonables.** Tope de cantidad, de total y de pago recibido; vencimiento de un crédito con máximo; la serie de folios, solo con letras, números y guion.
- [ ] **M14 Importación.** Avisar cuando dos filas traen el mismo SKU, y mostrar en la vista previa el precio anterior y el nuevo.
- [ ] **M15 Imágenes.** Validar el contenido completo y las dimensiones, no solo el encabezado.
- [ ] **M16 Reenvío simultáneo.** El segundo envío de la misma venta recibe 409 y la app lo tomaría como rechazo. Responder algo que la app reintente.
- [ ] **M17 Token viejo.** Si se usa un token de renovación ya cambiado, cerrar esa sesión: pudo ser robado.
- [ ] **M20 Red local.** PowerSync escucha en toda la red. En `dev`, solo en `127.0.0.1`.
- [ ] **Nombres repetidos.** «efectivo» y «EFECTIVO», o dos clientes con el mismo teléfono, se aceptan sin aviso.

**Formas de pago con el catálogo del SAT** *(decidido por el propietario el 2026-12-29)*

- [ ] **Catálogo global `cat_forma_pago`** con la clave del SAT: 01 efectivo, 02 cheque, 03 transferencia, 04 tarjeta de crédito, 05 monedero electrónico, 08 vales de despensa, 28 tarjeta de débito y 99 por definir. Cotejar con el catálogo oficial `c_FormaPago` antes de la migración.
- [ ] **El negocio solo activa o desactiva.** Desaparecen el alta y la edición de formas de pago. Efectivo no se puede apagar.
- [ ] **El crédito es una condición de la venta,** no una forma de pago. El abono usa la misma lista que la venta.
- [ ] **Migración de lo existente** por su tipo. Las tarjetas ya cobradas quedan «sin especificar», porque no se guardó si eran de débito o de crédito.

Esto **no agrega facturación**, CFDI ni PAC.

**Recursos**

- [ ] **Sincronizar menos.** Bajan 33 catálogos y la app menciona 8; bajan todas las ventas desde siempre. Bajar solo los catálogos que la app usa y las ventas de los últimos 90 días, y consultar lo anterior con conexión. Una venta sin subir nunca se quita del equipo.
- [ ] **Bitácora.** Ya ocupa el 46 % de la base de `dev`. Medir con datos de volumen y proponer cómo archivar sin borrar.
- [ ] **Prueba conjunta** de la app y la API: vender, abonar y cancelar. Habría encontrado C3.

**Comprobado y sin fallas:** aislamiento entre negocios; folios, límites de crédito, abonos y cancelaciones simultáneos; la bitácora sin teléfonos ni correos en claro; y la baja de un miembro, que cierra su sesión al instante.

**Criterio de cierre:** cada punto tiene su prueba en verde y la suite completa pasa.

## Criterios de aceptación

Los marcados se comprobaron el 2026-12-28 con la suite completa: 568 pruebas en verde. La Fase 19 los vuelve a ejecutar todos antes del cierre.

| # | Criterio | Fase | Cumplido |
|---|----------|------|----------|
| 1 | `make up` levanta en local PostgreSQL, Redis, PowerSync y la API. El entorno `test` se conecta a su base en el servidor propio cuando exista | 3 | ⬜ |
| 2 | Una prueba demuestra la guarda contra mezclas: la API se niega a arrancar si la base no corresponde al entorno activo | 3 | ✅ `tests/test_guard.py` |
| 3 | Las migraciones corren y `catalog` ofrece CRUD completo con permisos, bitácora e inactivación | 6 | ✅ `modules/catalog/tests`, y las migraciones 0001 a 0013 aplicadas |
| 4 | Una prueba demuestra que un negocio no puede leer ni escribir datos de otro, también con Row-Level Security | 4, 6 | ✅ `tests/test_tenant_isolation.py` y `modules/catalog/tests` |
| 5 | Un solo archivo de rutas, y una prueba o regla de CI que falla si aparece un `urls.py` en `modules/` | 3 | ✅ `tests/test_routes.py` |
| 6 | Ningún viewset de módulo contiene lógica propia | 6 | ⬜ |
| 7 | El esquema OpenAPI se publica | 6 | ✅ `docs/openapi.yaml`, comprobado por el CI |
| 8 | Con `LoggingGateway`, completar una venta genera un envío de ticket con estado enviado | 9 | ✅ `modules/messaging/tests` |
| 9 | CI en verde y el README explica cómo levantarlo | 19 | ⬜ |
| 10 | `docs/` contiene los ADR de PowerSync en Tauri, cifrado local, cifrado de la información sensible, login con Google por plataforma y modelo de permisos | 5, 19 | ⬜ |
| 11 | La base rechaza un `DELETE` hecho con la conexión de la API, y cada cambio queda en la bitácora con su antes, su después, el usuario y la dirección IP | 4 | ✅ `tests/test_tenant_isolation.py` y `tests/test_audit.py` |
| 12 | Toda tabla creada cumple las convenciones de nombres, verificado por una prueba contra la base real | 4 | ✅ `tests/test_database_conventions.py` |
| 13 | Ningún dato sensible está en claro en la base, y después de rotar la llave todos se siguen leyendo | 4 | ✅ `tests/test_encryption.py` y `modules/sync/tests` |
| 14 | La base y la API trabajan en UTC-6 | 3 | ✅ `tests/test_time_zone.py` |
| 15 | Los dieciséis módulos están implementados, con pruebas de permisos y de aislamiento entre negocios | 5 a 16 | ⬜ |
| 16 | Una prueba cambia un producto de $300 por uno de $400, cobra $100 y, al repetir la petición, no duplica devolución, caja ni inventario ([DEV-01](docs/requisitos/dev-01-devoluciones-y-cambios.md)) | 12 | ⬜ |
| 17 | Una prueba demuestra que un anticipo o una comisión ya pagada no se aplica dos veces y que el saldo del empleado cuadra ([SUE-01](docs/requisitos/sue-01-sueldos.md)) | 15 | ⬜ |
| 18 | Una prueba demuestra que un gasto personal pagado de la caja no altera el resultado del negocio y que un empleado sin permiso no lo recibe por ninguna vía ([GAS-01](docs/requisitos/gas-01-gastos-personales-y-negocio.md)) | 15 y 17 | ⬜ |

## Preguntas abiertas

1. **Aprobación por escrito (subfase 1.6).** N1 a N6 de `docs/convenciones-bd.md` y M1 a M6 y M8 a M12 de `docs/erd.md` están aplicados con la recomendación indicada desde que el propietario ordenó empezar. Falta su aprobación expresa del modelo y de `docs/plan-tecnico.md`.
2. **Cambios al proyecto de WhatsApp (subfases 9.8 y 9.9).** El propietario quiere que pueda enviar desde dos cuentas personales usando dos navegadores distintos, y lo detallará más adelante. Ese proyecto hoy automatiza WhatsApp Web con una sola cuenta, se usa por línea de comandos y tiene un límite diario de mensajes. No bloquea `LoggingGateway`.
3. **Mitsu Asistente (Fase 18).** Su proyecto ya está en la carpeta de trabajo. El propietario indicó que su base debe mejorarse porque no guarda contexto, y que eso se ve cuando esta API esté terminada. Mientras tanto no se toca.
4. **Servidores propios (Fase 21, antes base de `test` en la nube).** Decidido el 2026-12-29: cuál es la PC principal, que la segunda es de respaldo y que se empieza en red local. Falta el dominio y saber si cada proveedor da IP pública; solo hacen falta para la etapa 2.
5. **Docker en el equipo de desarrollo (subfase 3.4).** Docker Desktop no arranca: Windows tiene apagada la característica "Plataforma de máquina virtual". Activarla necesita permisos de administrador y reiniciar. Ya no bloquea PowerSync: por decisión del propietario del 2026-12-18 corre compilado desde su código, sin Docker.
6. **Proteger `main` (subfase 2.7).** Es un cambio en la configuración del repositorio en GitHub: lo decide el propietario.
7. **Políticas de los requisitos del 2026-12-22.** Siguen sin decidir y están en la sección «Decisiones pendientes del propietario» de [DEV-01](docs/requisitos/dev-01-devoluciones-y-cambios.md), [SUE-01](docs/requisitos/sue-01-sueldos.md), [GAS-01](docs/requisitos/gas-01-gastos-personales-y-negocio.md) y [UX-01](https://github.com/AltairFer2/companion-app/blob/main/docs/requisitos/ux-01-experiencia-por-giro.md). Condicionan solo la parte que las necesita.
8. **Con qué se identifica quien entra con contraseña (Fase 20).** Recomendado: su correo, porque sirve para recuperar la contraseña y para unir la cuenta con la de Google. Un nombre de usuario aparte exige una columna y reglas nuevas, y quien no tenga correo dependería del propietario para recuperar su acceso.

Resueltas el 2026-12-29: las cinco de la auditoría (formas de pago, descuentos, ventas ya cobradas, costos e historial por equipo). Están en [Decisiones fijas](#decisiones-fijas-de-este-repositorio).

Resueltas el 2026-12-13: los puntos P1 a P9 de la base; ventas y clientes sí se desarrollan; el alcance es el sistema completo; solo Android por ahora; Firebase de `test` es el proyecto de companero-rol y `dev` usa el emulador; repositorios públicos y sin licencia.

## Lo que no se debe hacer

- No tocar `mitsu_asistente` ni su código hasta que el propietario lo pida.
- No modificar el proyecto de WhatsApp sin un plan aprobado por el propietario (subfase 9.8).
- No trabajar nada del DWH: está en pausa hasta que companion-api y companion-app estén completos.
- No borrar registros ni dar permiso de `DELETE` a la conexión de la API.
- No crear índices, ni tablas o columnas en inglés.
- No guardar un dato sensible en claro, ni escribir la llave maestra en la base, en un archivo del repositorio o en un registro de errores.
- No editar un archivo de `migraciones/` que ya tiene commit.
- No agregar una dependencia sin decir por qué se necesita.
- No reportar éxito sin haber corrido las pruebas. Si algo falla, se reporta con el error real.
- No agregar facturación electrónica, CFDI ni integración con un PAC.
- No crear scripts ni infraestructura de despliegue, salvo los de la Fase 21.
- No depender de una VPN, como Tailscale, para que la app llegue a la API: ni en pruebas ni en uso real.
- No poner a ninguna IA como autora o coautora de un commit.

## Bitácora

Una línea por sesión de trabajo: fecha, fase y qué cambió.

- 2026-12-13 · Flujo de trabajo · Registrada la sincronización segura con el remoto al recibir cada prompt; `fetch` completado, sin commits remotos pendientes ni divergencia. Conservados los cambios locales de preparación del entorno; sin commit ni push.

- 2026-12-13 · Preparación del entorno · Instalados uv y 90 paquetes Python en `.venv`; PostgreSQL 19.0 portátil verificado en loopback:5434 con `companion_pos_dev` vacía y tres usuarios. Agregados controles locales y documentación. Por instrucción del propietario se evita Docker; no se implementó el modelo ni se cerraron fases. Sin cambios en MITSU ni publicación en Git.

- 2026-12-13 · Preparación · Se creó este tablero con 9 fases y sus subfases.
- 2026-12-13 · Fase 1 · Primer borrador de `docs/convenciones-bd.md` y `docs/erd.md`: 67 tablas en tres esquemas propuestos, con nombres en inglés.
- 2026-12-13 · Fases 1 y 2 · El propietario dictó las reglas de la base (todo en español, esquema `cat`, llaves `_pk` y `_fk` con restricción nombrada, normalización, cuatro campos de auditoría, bitácora con dirección IP, tres usuarios de base de datos, nunca borrar, sin índices). Se rehicieron los dos documentos: 112 tablas en cuatro esquemas. Se agregó la venta y clientes, y el tablero pasó a 10 fases. Los commits usan el formato `ADD:`, `MOD:`, `FIX:`, `UPD:`, `DOC:`. Se inició el repositorio local con su primer commit.
- 2026-12-13 · Fases 1 y 2 · El propietario confirmó P1 a P9 y agregó reglas: servidores en UTC-6, cifrado de la información sensible en dos capas con rotación automática, bitácora con un registro del antes y otro del después, base de `dev` local y de `test` en la nube, y migraciones en la carpeta `migraciones/` con un archivo por commit. El modelo pasó a 116 tablas. **El alcance dejó de ser un esqueleto:** el tablero pasó a 19 fases y cubre los dieciséis módulos. Se publicó el repositorio en GitHub.
- 2026-12-13 · Fases 1 a 6 · El propietario ordenó empezar las fases para una demo. Se construyó el proyecto Django (entornos, guarda contra mezclas, ruta única), las migraciones 0001 a 0004 en SQL con sus reversas, la capa `common` (auditoría y bitácora por disparadores, aislamiento por negocio con Row-Level Security, cifrado en dos capas con rotación, permisos, eventos, idempotencia, servicio y viewset genéricos), y los módulos `org`, `iam`, `audit` y `catalog`. 188 pruebas en verde con ruff y mypy estricto limpios. Se trabajó contra un PostgreSQL 18 local porque Docker no arranca en el equipo: quedan pendientes el Docker Compose probado y PowerSync. Diferencias con `docs/erd.md` anotadas en ese documento.
- 2026-12-13 · Fase 7 · Migración 0005 con clientes, formas de pago y la venta (partidas, desglose de impuestos y pagos). Módulos `customers` (teléfono y correo cifrados, búsqueda por teléfono exacto con huella, consentimiento de WhatsApp con fecha) y `sales` (precios tomados del catálogo y nunca del cliente, folio por serie del dispositivo, cambio solo de efectivo, cancelación con motivo, evento `venta.completada` en la misma transacción). Vender exige una sesión ligada a un dispositivo enrolado. 243 pruebas en verde, ruff y mypy limpios, contrato OpenAPI regenerado.
- 2026-12-13 · Fase 5 · El propietario pidió que ningún token de sesión viva en el almacenamiento local del navegador. Sesión por cookie `HttpOnly` para la app web (ADR 0003), con protección contra peticiones de otro sitio. Migración 0006: temas, tipos de archivo, `sis_archivo`, perfil de la persona (foto, icono, portada, tema oscuro por omisión) y logotipo, teléfono y dirección del negocio. Subida de imágenes validada por contenido y entrega pública por ruta no adivinable. Se corrigió el límite de intentos, que fallaba con peticiones autenticadas fuera de las pruebas. 308 pruebas en verde, ruff y mypy limpios, contrato OpenAPI regenerado.
- 2026-12-18 · Entorno local · Se bajaron del remoto el proyecto Django y las migraciones 0001 a 0006, y se puso en marcha la API en este equipo: `.env.dev` con las variables `COMPANION_*`, usuarios con los nombres del CI, Python 3.14, migraciones aplicadas y 308 pruebas en verde con `PYTHONUTF8=1`. La API se movió al puerto 8010 porque MITSU de producción ocupa el 8000. Se instaló el JDK 21 de Temurin para el emulador de Firebase. Inicio de sesión comprobado de punta a punta con el emulador. Sin commit ni push.
- 2026-12-18 · Clientes, crédito y catálogo · Por pedido del propietario: crédito a clientes (migración 0008: `credito_activo`, `limite_credito` y `tasa_credito` en el cliente, créditos con plazo en pagos o fecha límite, abonos y ticket con saldo, módulo `finance`), la tasa de 2 % a 30 % es **de cada cliente** y no del negocio, cliente VIP con descuento de 5 % a 50 % (migración 0009) que la venta aplica a las partidas sin descuento propio, consumo del cliente de contado y a crédito (`GET /sales/customer-summary/`), cambio y alta de negocios desde la sesión (`POST /auth/switch/`), categorías sugeridas por giro y el comando `prepare_catalogs` para negocios ya registrados. 358 pruebas en verde, ruff y mypy limpios, contrato OpenAPI regenerado. Sin commit ni push.
- 2026-12-18 · Catálogo y crédito · Por pedido del propietario: marcas por negocio (migración 0010: `ope_marca` y `id_marca_fk` en el producto), marcas sugeridas por giro (24 de papelería), palabras clave en las categorías sugeridas y presentaciones sugeridas por categoría; `GET /products/suggest/?name=` propone la categoría, la marca y las presentaciones a partir del nombre (sin acentos ni plurales); `GET /credit-accounts/` lista a los clientes con crédito activo, con su saldo, sus créditos vigentes y lo disponible, aunque no deban nada. 371 pruebas en verde, ruff y mypy limpios, contrato OpenAPI regenerado. Sin commit ni push.
- 2026-12-18 · Fase 10.5 · Por pedido del propietario (etapa 3, traer datos de otros sistemas): importación genérica desde Excel (`.xlsx`) o CSV en `common/imports.py` y la acción `POST /<recurso>/import/` del viewset genérico, publicada solo por los recursos que declaran su `Importer`. Productos (nombre, SKU o código de barras, categoría, marca, costo, precio, descripción; crea las categorías y marcas que falten) y clientes (nombre, teléfono, correo, límite de crédito, notas). Reconoce las columnas por su título, sin acentos ni mayúsculas, y acepta una asignación elegida; sin `confirm` solo revisa y deshace todo; cada fila pasa por el mismo serializador y servicio que el formulario, con sus permisos; las que ya existen (mismo SKU o teléfono, o mismo nombre) se actualizan. Límites: 5 MB y 5000 filas. Dependencias nuevas: `openpyxl` 3.1.5 y `defusedxml` 0.7.1 (y `types-openpyxl` para mypy). 404 pruebas en verde, ruff y mypy limpios, contrato OpenAPI regenerado. Sin commit ni push.
- 2026-12-18 · Catálogo · Reporte del propietario: las presentaciones no se guardaban. Un producto simple descartaba el nombre de su variante y no admitía más de una. Ahora el tipo simple o con variantes se deduce de las presentaciones (con nombre o con varias, es con variantes); el servicio y la receta se respetan. 405 pruebas en verde. Sin commit ni push.
- 2026-12-18 · Fase 10.5 · Prueba del propietario con el reporte de existencias de Aronium (sin precio por pieza): la importación ya no rechaza el archivo si falta una columna obligatoria, la reporta en `missing_fields` y espera a que se elija; el precio se calcula con Total ÷ Cantidad cuando no viene, «Cost price» se reconoce como costo y «(none)» como celda vacía. Revisado en local con el archivo real (sin subirlo): 742 de 951 productos entran; los 209 sin existencia piden su precio a mano. 406 pruebas en verde. Sin commit ni push.
- 2026-12-18 · Fase 10.5 · Por pedido del propietario: el sistema también captura servicios. El producto acepta `is_service` (un servicio no lleva inventario y puede tener varias presentaciones, como «Carta» y «Oficio»), y la importación reconoce el servicio por su nombre (copias, impresiones, actas, recargas…) o por una columna «Producto o servicio». Cada fila se puede corregir antes de guardar: el reporte describe los campos corregibles (`input`, `editable` y `choices` con las categorías, marcas y tipos del negocio) y lo tomado de cada fila (`values`), y la petición acepta `overrides` por número de fila. Revisado en local con el archivo real de Aronium (sin subirlo): 742 de 951 entran, 39 de ellos como servicio; los 209 sin existencia piden su precio en la fila. 411 pruebas en verde, ruff y mypy limpios, contrato OpenAPI regenerado. Sin commit ni push.
- 2026-12-18 · Catálogo · Por pedido del propietario: el servicio se reconoce por su nombre en cualquier giro. Migración 0011: `palabras_servicio` en `cat_tipo_negocio` (papelería, ferretería, abarrotes, restaurante y otro), con frases «corte+vidrio» que piden todas sus palabras para no confundir un «Disco de corte»; se usan las de todos los giros. `GET /products/suggest/` entrega `is_service`, y la importación ya no le pide existencia a un servicio, solo su precio. Revisado en local con el archivo real: 51 servicios reconocidos (22 con precio y 29 que lo piden) y 180 productos sin existencia. 422 pruebas en verde, ruff y mypy limpios, contrato OpenAPI regenerado. Sin commit ni push.
- 2026-12-18 · Fase 8 · `sync` y PowerSync, siguiendo el orden de las fases. Migración 0012: el teléfono y el correo cifrados del cliente pasan a `ope_cliente_contacto` y la credencial del dispositivo a `sis_dispositivo_credencial`, porque PowerSync copia las tablas completas; se crea la publicación `powersync` y `sis.publicar_para_dispositivos`, que se niega a publicar una tabla con datos sensibles; los datos cifrados siguen sirviendo sin volver a cifrarse. `POST /sync/token/` y `GET /sync/jwks/` (Ed25519, variable nueva `COMPANION_LLAVE_SINCRONIZACION`), `POST /sync/upload/` por el viewset de cada recurso marcado `syncable`, y `powersync/sync-config.yaml` con Sync Streams. PowerSync 1.23.0 compilado desde su código, sin Docker, con un parche local de una línea para Windows; replicó el catálogo de `dev` y bajó 323 filas de 41 tablas, solo del negocio del token y sin datos sensibles; un token falsificado se rechaza. Corrección: su licencia es FSL 1.1, no Apache 2.0, y permite este uso. ADR 0004. 441 pruebas en verde, ruff y mypy limpios, contrato OpenAPI y tipos de la app regenerados. Sin commit ni push.
- 2026-12-18 · Fase 5 de la app · Documentación de la operación sin conexión: [docs/sincronizacion-en-dispositivos.md](docs/sincronizacion-en-dispositivos.md) (qué funcionó en web y qué falta en Android) y [ADR 0005](docs/adr/0005-cifrado-de-la-base-local.md), propuesto, sobre cifrar la base local (SQLCipher en Android; para la web, la opción A queda como propuesta con su alcance) y sobre el trato de la base anterior y su cola, después de la prueba de dos negocios en un mismo navegador. Sin cambios de código. Sin commit ni push.
- 2026-12-22 · Fase 2 y Fase 5 de la app · Publicación de `main` en `50d2b91f084b06c5274f59518ce4609a1d8b4ffd` (antes en `e412a06`), por hash exacto y sin forzar: `3e5b854` (dos pruebas que fijan la versión inicial 1 de un registro nuevo; la API no cambió) y tres commits de documentación del ADR 0005 (`083c978`, `2987a57` y `50d2b91`). El CI pasó en GitHub con «Lint», «Tipos», «Pruebas» y «Contrato OpenAPI al día» (<https://github.com/AltairFer2/companion-api/actions/runs/51102671677>), y con esa corrida se marcó la subfase 2.6; la Fase 2 sigue en curso porque falta proteger `main` (2.7). Después se publicó companion-app en `8c37d9e`, con su CI en verde (<https://github.com/AltairFer2/companion-app/actions/runs/51103374365>). En esta sesión solo cambió documentación: sin código, migraciones ni servicios. El [ADR 0005](docs/adr/0005-cifrado-de-la-base-local.md) sigue propuesto: la transición a la base cifrada se probó con bases ficticias aisladas, contra una copia aislada de PowerSync `v1.32.2`; no se migraron bases de la instalación principal y el servicio habitual sigue en 1.23.0.
- 2026-12-22 · Fase 5 de la app · Publicación de `main` en `20e199ab83efd243885c515eb1a9efc7971ff590` (antes en `50d2b91`), por hash exacto y sin forzar: un commit de documentación, con este README y el [ADR 0005](docs/adr/0005-cifrado-de-la-base-local.md), que registra el ensayo en la tablet de cerrar sesión durante el paso a la base cifrada y las correcciones del ciclo de liberación de bases de companion-app. El CI pasó en GitHub con «Lint», «Tipos», «Pruebas» y «Contrato OpenAPI al día» (<https://github.com/AltairFer2/companion-api/actions/runs/51144201814>). Después se publicó companion-app en `5b9621f`, que incluye la corrección `e484a47`, con su CI en verde (<https://github.com/AltairFer2/companion-app/actions/runs/51145077569>). En este repositorio solo cambió documentación: sin código, migraciones ni servicios. Esas correcciones están comprobadas solo con pruebas automáticas. El ADR 0005 sigue propuesto: sus decisiones abiertas y lo que falta para autorizar la transición no cambiaron, y el servicio habitual de PowerSync sigue en 1.23.0.
- 2026-12-22 · Fase 5 de la app · Cierre documental de la subfase 5.7 y de la Fase 5 de companion-app, autorizado por el propietario. En este repositorio cambian el [ADR 0005](docs/adr/0005-cifrado-de-la-base-local.md) y [docs/sincronizacion-en-dispositivos.md](docs/sincronizacion-en-dispositivos.md), que ya no da por pendiente la subfase 5.6 de la app y cita el estado nuevo del ADR. El estado del ADR pasa de «propuesto» a «aceptado en parte» y separa tres cosas: la evaluación de Android, aceptada; las decisiones operativas, que siguen como propuestas una por una; y la activación en la instalación principal, sin autorizar. No se aprobó el ADR completo ni, en bloque, las siete decisiones que tomó la implementación. El ADR agrega la lista [«Pendientes que condicionan habilitaciones futuras»](docs/adr/0005-cifrado-de-la-base-local.md#pendientes-que-condicionan-habilitaciones-futuras): recuperación de bases y llaves, cierre de sesión con operaciones pendientes y cierre forzado, dependencia alfa y versión del servicio, pruebas pendientes en dispositivo y decisión de cifrado web, cada uno con la habilitación que condiciona. La Fase 7 de este repositorio, de la que depende la Fase 6 de la app, ya estaba completada. Solo documentación: sin código, migraciones ni servicios. El servicio habitual de PowerSync sigue en 1.23.0 y no se autorizó ningún descarte de datos.
- 2026-12-23 · Fases 9 a 17 · Incorporación al roadmap de cuatro requisitos confirmados por el propietario: [DEV-01](docs/requisitos/dev-01-devoluciones-y-cambios.md) (12.3), [SUE-01](docs/requisitos/sue-01-sueldos.md) (15.7), [GAS-01](docs/requisitos/gas-01-gastos-personales-y-negocio.md) (15.3 y 17.8) y [UX-01](https://github.com/AltairFer2/companion-app/blob/main/docs/requisitos/ux-01-experiencia-por-giro.md) (transversal, con su especificación en companion-app). Cada especificación anota lo que `docs/erd.md` no cubre hoy; el modelo no se cambió. Solo documentación: sin código, contrato, migraciones ni servicios. El propietario confirmó las numeraciones 15.7 y 17.8. Las políticas pendientes siguen sin decidir. No se corrieron pruebas funcionales.
- 2026-12-23 · Fase 7 · Formas de pago iniciales desde el registro, requisito previo de la subfase 6.5 de companion-app. Antes solo se creaban la primera vez que alguien consultaba `GET /payment-methods/` con conexión, así que un negocio que nunca lo abría no tenía con qué cobrar. Ahora el registro del negocio llama a `sales.ensure_default_payment_methods()` en su misma transacción, y de ahí bajan al dispositivo por la sincronización. Para los negocios ya registrados hay un comando nuevo, `prepare_payment_methods`, con el mismo patrón que `prepare_catalogs`; se puede repetir. La regla es una sola en los tres caminos: se crean únicamente si el negocio no tiene ninguna forma de pago, contando las inactivas, de modo que nunca se duplican ni se repone o reactiva lo que el negocio inactivó, aunque las haya inactivado todas. `GET /payment-methods/` conserva su creación como red de seguridad y su respuesta no cambia. `iam` importa a `sales` dentro de la función de registro, porque `sales` ya depende de `iam` y un import al inicio cerraría el ciclo; se descartó un evento de dominio porque se entrega después y el negocio no nacería con ellas. Sin migraciones, dependencias ni cambios en el contrato OpenAPI, y sin cambios en companion-app. Pruebas nuevas: el negocio nace con ellas sin consultar nada y aisladas del otro negocio; el comando puebla al que no tenía y no duplica al repetirse; inactivar una o todas no las trae de vuelta, ni con el comando ni al listar; y el negocio anterior las sigue recibiendo al listar. 467 pruebas en verde, ruff y mypy limpios, contrato OpenAPI al día. El comando no se ejecutó en `dev`: espera la confirmación del propietario.
- 2026-12-23 · Fase 5 · Credencial del dispositivo por cookie para el navegador, requisito previo de la subfase 6.5 de companion-app. Vender exige una sesión ligada a un dispositivo enrolado, y en el navegador no hay dónde guardar su credencial sin dejarla al alcance del código de la página. Ahora `POST /devices/` con `X-Session-Transport: cookie` desde un origen permitido deja la credencial en la cookie `companion_device_<id del negocio>` (`HttpOnly`, `SameSite=Strict`, `Secure` salvo en `dev`, ruta `/api/v1/auth/`, 400 días) y la devuelve vacía en el cuerpo. `/auth/exchange/`, `/auth/refresh/` y `/auth/switch/` la leen con las mismas condiciones y ligan la sesión al dispositivo del negocio al que se entra; renovar solo liga la sesión que no tenía dispositivo, y cada una de esas respuestas vuelve a poner la cookie con su plazo entero. Hay una cookie por negocio para que quien trabaja en varios desde el mismo navegador conserve el dispositivo de cada uno. `/auth/logout/` no la retira. Si la credencial ya no sirve (dispositivo revocado, de otro negocio o un valor cualquiera), la sesión abre sin dispositivo, con `device` nulo en el resumen, y vender responde `dispositivo_requerido`; la cookie se conserva y vuelve a servir si el dispositivo se reactiva. Sin el encabezado nada cambia: Android recibe y envía la credencial en el cuerpo, y una credencial equivocada en el cuerpo sigue respondiendo 401. El ajuste `REFRESH_COOKIE_SECURE` pasa a llamarse `AUTH_COOKIES_SECURE`, porque ya vale para las dos cookies. Sin migraciones ni dependencias. El contrato cambia solo en dos descripciones (`POST /devices/` y `/auth/logout/`). Límites: la API no ofrece cómo retirar la cookie (se revoca el dispositivo); `/auth/device/` y `/auth/pin/` siguen recibiendo la credencial en el cuerpo, así que la entrada con PIN desde el navegador queda sin resolver; una credencial de la cookie que ya no sirve se ignora sin dejar registro en la bitácora. Detalle en la ampliación del [ADR 0003](docs/adr/0003-sesion-por-cookie-e-imagenes.md). Trece pruebas nuevas en `modules/iam/tests/test_device_cookie.py`; nueve fallaban antes del cambio y cuatro protegen lo que ya funcionaba. Ocho protecciones se comprobaron rompiéndolas una por una. Suite completa: 480 pruebas en verde, `ruff` y `mypy` sin errores y contrato OpenAPI al día. Comprobado solo con pruebas automáticas: no se probó en un navegador, y la API de `dev` no se reinició con este cambio.
- 2026-12-24 · Fase 7 · Soporte de la API para la venta cobrada sin conexión, primer paso de la subfase 6.6 de companion-app. El propietario aprobó ese día las doce decisiones del diseño de la 6.6. Una venta ya subía por `/sync/upload/`, pero con el precio del catálogo en el momento de subir: si el precio cambiaba entre el cobro y la subida, quedaba registrada con otro total. Ahora la venta acepta dos datos opcionales. `unit_price`, en cada partida, es el precio que el dispositivo cobró; solo se respeta cuando la venta llega por `/sync/upload/` (origen `sincronizacion`) con el permiso `ventas.venta.crear`. En `POST /sales/` se ignora y el precio sigue saliendo siempre del catálogo. Una partida que no lo trae toma el del catálogo; el costo y los impuestos salen siempre del servidor. `expected_total`, en la venta, es el total que se cobró: si el servidor calcula otro (por ejemplo, porque cambió un impuesto), rechaza la venta con el código nuevo `total_distinto` (422), con los dos totales en `data` (`total` y `expected_total`), y no registra nada. Se revisa antes que los pagos, para que ese sea el motivo que se informa, y vale también en `POST /sales/`. Sin migraciones, dependencias ni índices: ninguno de los dos datos se guarda aparte. No cambian el dispositivo enrolado, la sucursal permitida, los permisos, el aislamiento entre negocios, el folio, el evento `venta.completada` ni la idempotencia. El contrato cambia en la venta y su partida; de paso, `unit_price` deja de figurar como obligatorio en la respuesta de la partida, aunque la API lo sigue devolviendo siempre. Dieciséis pruebas nuevas en `modules/sales/tests/test_sales.py` (496 en total): nueve fallaban antes del cambio y siete fijan lo que ya funcionaba y no tenía prueba por esa ruta (venta con dos productos y dos formas de pago con su folio y su evento, reenvío sin duplicar, sin dispositivo, sin permiso, sucursal ajena, aislamiento entre negocios y descuento de la partida). Diecinueve protecciones se comprobaron rompiéndolas una por una: diecisiete las delató una prueba; quitar `write_only` de `expected_total` solo lo delata el contrato, y quitar la comprobación del cliente no cambia nada porque el cálculo del descuento hace la misma (al quitar las dos, la prueba de aislamiento falla). `ruff`, `mypy` y la suite completa en verde, contrato OpenAPI al día. Para el paso siguiente: subir de nuevo una venta ya registrada con otra llave responde `datos_invalidos` con el campo `id`, no `duplicado`. También se registró en el [ADR 0005](docs/adr/0005-cifrado-de-la-base-local.md) la decisión del propietario sobre la base en claro con pendientes (se conserva al cerrar o perder la sesión, sin descarte; aviso al cambiar de negocio; constancia de las ventas rechazadas; límite aceptado de la persona revocada con pendientes), y en el [ADR 0004](docs/adr/0004-sincronizacion-con-powersync.md) la regla de la venta que sube. Esa decisión está tomada y sin implementar: es parte de la 6.6 de la app. Comprobado solo con pruebas automáticas; la API de `dev` no se reinició con este cambio y companion-app no se tocó.
- 2026-12-24 · Fase 5 · Última conexión del dispositivo al ligar la sesión. La prueba de las subfases 6.5 y 6.6 de companion-app en una tableta Android mostró que el dispositivo recién preparado seguía sin fecha de última conexión después de ligarse dos veces. `last_seen_at` solo se anotaba al abrir una sesión que ya llegaba con su dispositivo, que es el camino del navegador con la credencial en la cookie; Android liga la sesión después, con `POST /auth/device/`, y ahí no se anotaba. Ahora `attach_device` la anota al ligar, en la misma transacción: una credencial equivocada no anota nada. Prueba dirigida en `modules/iam/tests/test_administration.py`, que fallaba antes del cambio, y dos protecciones comprobadas rompiéndolas. Suite completa: 497 pruebas en verde, con `ruff`, formato y `mypy` estricto sin errores. No cambia el contrato OpenAPI ni hay migración.
- 2026-12-25 · Fase 7 · Ajustes de la API para el cobro a crédito, primer paso de la subfase 6.10 de companion-app. El propietario aprobó ese día las doce decisiones del diseño de la 6.10; cuatro son de este repositorio y todas quedan en `grant_credit` y en la venta, sin tocar el modelo. **El límite cuenta el interés.** El límite de crédito es lo más que un cliente puede deber, y lo que debe lleva el interés; al validar solo se sumaba el importe del crédito nuevo, así que un cliente podía quedar debiendo más que su límite. Ahora se compara lo que ya debe más el importe **con su interés**; lo que llega justo al límite se otorga. Vale igual para el crédito otorgado desde `POST /credits/`, y el mensaje del rechazo dice el total con interés. **La tasa de una venta.** `credit_terms.rate` solo lo decide quien tiene `clientes.credito.configurar`: una venta que llega con una tasa distinta a la del cliente, de alguien sin ese permiso, se rechaza con 403 `permission_denied` y no guarda nada, por `POST /sales/` y por `/sync/upload/`. Sin `rate` se aplica la tasa del cliente, y mandar esa misma tasa se acepta. La revisión vive en `customers.ensure_can_charge_rate`, que `sales` llama desde su servicio. **La fecha del crédito.** El crédito de una venta se fecha con el `occurred_at` de la venta, y de ese día parte su calendario de pagos. Antes contaba el momento en que el servidor la recibía: una venta cobrada sin conexión recorría sus fechas al día en que subía, y una fecha límite del mismo día del cobro se rechazaba si subía al día siguiente. `grant_credit` acepta `granted_at`; el crédito otorgado desde `POST /credits/` no lo manda y sigue con la hora del servidor. **La concurrencia.** El candado de los créditos del negocio se toma antes de validar el límite, no al asignar el folio: dos créditos simultáneos al mismo cliente ya no pasan los dos la validación con la misma deuda. Nueve pruebas nuevas en `modules/finance/tests/test_credits.py` y `modules/sales/tests/test_sales.py`, entre ellas una venta a crédito subida por `/sync/upload/` con `credit_terms` anidado, que otorga el crédito con la fecha del cobro; trece protecciones comprobadas rompiéndolas una por una, todas detectadas, y restauradas. Suite completa: 506 pruebas en verde, con `ruff`, formato y `mypy` estricto sin errores. No cambia el contrato OpenAPI ni hay migración.
- 2026-12-26 · Fase 9 · Bloque A de los tickets por WhatsApp, con las catorce decisiones que el propietario aprobó ese día. Migración 0013 y módulo `messaging`: al completar una venta con cliente queda un envío pendiente y otra tarea lo manda en tres pasos (apartarlo, mandarlo sin transacción abierta y anotar el resultado), así que un gateway lento no detiene a nadie ni manda dos veces. Todo sale con `LoggingGateway`, marcado como simulado: **no se manda ningún mensaje**. **Teléfonos.** Diez dígitos sin `+` son de México y ahora se guardan con `+52`; antes `5512345678` quedaba como `+5512345678`, con la lada de Brasil. Lo que ya trae `+` se respeta. `fix_phone_codes` cuenta los guardados sin lada y solo los corrige con `--confirmar`; no se ha corrido en `dev`. **Redis.** Una falla al publicar una tarea ya no llega a quien vende: la venta se guarda, el registro queda pendiente y dos barridos cada cinco minutos lo retoman. **Capa común.** Se extrajeron `common/background.py`, `common/locks.py` y `common/formatting.py` de lo que ya se repetía, y un viewset puede pedir el permiso de otro recurso de su módulo. Suite completa: 568 pruebas en verde, con `ruff`, formato, `mypy` estricto y contrato OpenAPI al día; la 0013 se aplicó, se revirtió y se volvió a aplicar con la misma estructura. Falta aplicar en `dev` la migración, `sync_permissions` y las reglas de PowerSync, con autorización del propietario.
- 2026-12-26 · Fase 9 · El Bloque A quedó aplicado en `dev`, con autorización del propietario y después de publicarse: la migración 0013, `sync_permissions` (58 permisos) y las reglas de PowerSync. `fix_phone_codes` encontró 0 teléfonos por corregir y no se corrigió ninguno. Se comprobó con el cliente «PRUEBA FASE 9» y la venta `W-000039`: su envío, simulado, bajó al dispositivo sin el teléfono. Con esto queda resuelto lo que la línea anterior daba por faltante.
- 2026-12-26 · Fase 8 de la app · [ADR 0006](docs/adr/0006-powersync-en-tauri.md), PowerSync en la app de escritorio, por la subfase 8.10 de companion-app. Se probaron los dos motores en la ventana real de Tauri en Windows contra `dev`. El propietario eligió el web, con una sola conexión por ventana, y descartó el nativo, en alfa, porque necesitó parches propios para subir ventas. El [ADR 0005](docs/adr/0005-cifrado-de-la-base-local.md) ganó la parte del escritorio: la base queda en claro, igual que en el navegador. En `dev` quedaron seis ventas ficticias de $8.00 (`N-000001`, `N-000002`, `E-000001`, `E-000002`, `U-000001` y `U-000002`) y tres dispositivos `WINDOWS-810-…-PRUEBA`. Solo documentación: sin cambios de código, de migraciones ni del contrato. Para usar el escritorio contra la API local, `COMPANION_ORIGENES_PERMITIDOS` lleva `http://tauri.localhost` en `.env.dev`.
- 2026-12-28 · Tablero · Estatus al día: diez criterios de aceptación pasan a cumplidos, cada uno con la prueba que lo demuestra; el estado de las fases no cambia. La API se puso en marcha en otro equipo de desarrollo, con PostgreSQL 18 portátil: migraciones 0007 a 0013 aplicadas sobre una base que iba en la 0006, después de respaldarla, y PowerSync 1.23.0 compilado desde su código con el parche de una línea para Windows. Recorrido en un navegador con la app: registro de un negocio, alta de un producto y una venta cobrada, que subió con su folio. 568 pruebas, `ruff`, formato y `mypy` en verde, contrato OpenAPI al día. Solo cambia este archivo.
- 2026-12-29 · Tablero · Auditoría de las fases construidas, con ataques a la API en una base desechable, un recorrido de la app web y lectura del código: 3 fallas críticas, 15 altas, 20 medias y 9 bajas. Se agregan la Fase 20 (acceso por el servidor, contraseña y registro), la 21 (servidores propios, sin VPN) y la 22 (correcciones), con el orden de trabajo vigente y las decisiones pendientes. También, cómo dirigirse a cada persona. Solo cambia este archivo: ninguna falla está corregida todavía.
- 2026-12-29 · Tablero · El propietario aprobó las cinco decisiones de la auditoría: formas de pago con el catálogo del SAT, topes de descuento por rol, ventas ya cobradas siempre aceptadas, costos solo para tres roles y 90 días de ventas en cada equipo. Se ajustan la Fase 22 y la regla del SAT en `docs/convenciones-bd.md`. Sin cambios en el código.
