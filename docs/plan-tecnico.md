# Plan técnico de companion-api

Cómo está construido lo que ya existe y con qué versiones. Complementa a [convenciones-bd.md](convenciones-bd.md) (las reglas de la base) y a [erd.md](erd.md) (el modelo).

## 1. Versiones fijadas

Verificadas el 2026-12-13 contra PyPI y fijadas con versión exacta en `pyproject.toml` y `uv.lock`.

| Pieza | Versión | Para qué |
|-------|---------|----------|
| Python | 3.14 | Trae `uuid.uuid7()` en la biblioteca estándar |
| PostgreSQL | 18 | Trae `uuidv7()` nativo y `UNIQUE NULLS NOT DISTINCT` |
| Django | 5.2 LTS | Marco web. Con soporte hasta abril de 2028 |
| djangorestframework | 3.18 | API REST |
| django-filter | 26.2 | Filtros declarativos en los listados |
| drf-spectacular | 0.30 | Contrato OpenAPI que consume companion-app |
| psycopg (binary) | 3.3 | Controlador de PostgreSQL |
| celery + redis | 5.7 / 8.2 | Tareas en segundo plano: eventos y rotación de llaves |
| cryptography | 51 | AES-256-GCM y HKDF del cifrado en dos capas |
| pyjwt (crypto) | 2.15 | Verifica el ID token de Firebase y firma el token de Mitsu |
| argon2-cffi | 25.1 | Hash del PIN de los cajeros |
| openpyxl + defusedxml | 3.1 / 0.7 | Leer los archivos de Excel que se importan desde otros sistemas (Aronium, Eleventa, SICAR); defusedxml protege contra XML malicioso dentro del archivo |
| pytest, pytest-django, factory-boy | 9.2 / 4.14 / 3.3 | Pruebas |
| ruff, mypy, django-stubs, djangorestframework-stubs | 0.17 / 2.4 / 5.2 / 3.16 | Lint, formato y tipos estrictos |
| pre-commit | 4.7 | Lint y tipos antes de cada commit |

Lo que **no** se agregó y por qué:

- **firebase-admin.** Solo se necesita verificar un ID token: se hace con PyJWT y las llaves públicas de Google. Evita una dependencia grande y una cuenta de servicio con su archivo de credenciales.
- **django-environ.** `config/env.py` lee las variables en veinte líneas.
- **django-cors-headers.** `common/middleware.py` aplica una lista de orígenes permitidos en una clase pequeña.
- **Las aplicaciones de Django que crean tablas** (`admin`, `auth`, `sessions`, `contenttypes`). Todas las tablas son las del modelo, en español.

## 2. Migraciones en SQL

- La estructura vive en `migraciones/NNNN_nombre.sql`, con su reversa en `migraciones/reversa/`. Un archivo por commit que cambia la base.
- `python manage.py dbsetup` crea la base y los usuarios `companion_escritura` y `companion_lectura` con el usuario supervisor.
- `python manage.py dbmigrate` aplica en orden lo pendiente, cada archivo en su transacción, y lo registra en `sis_migracion` con el hash de su contenido. Si un archivo ya aplicado cambió, se detiene.
- `python manage.py dbmigrate --revertir --confirmar` deshace la última.
- Una prueba aplica todas las migraciones sobre una base desechable, las revierte una por una hasta dejarla vacía y las vuelve a aplicar.

## 3. Modelos sobre tablas que ya existen

- Todos los modelos son `managed = False`. Declaran su tabla (`db_table = "ope_producto"`) y cada columna en español (`db_column="nombre"`). La conexión usa `search_path = ope, sis, cat, aud`.
- `version` y los cuatro campos de auditoría los llena un disparador; el modelo los declara con `db_default` para que Django no los envíe y los reciba de vuelta.
- `objects` devuelve solo lo activo; `all_objects`, todo. `delete()` lanza un error: se inactiva.
- **Aislamiento entre negocios:** Row-Level Security forzada en cada tabla con `id_negocio_fk`. La API fija en cada transacción quién opera y en qué negocio con variables de sesión (`app.id_negocio`, `app.id_usuario`...) que salen del token, nunca del cliente.
- Pruebas que lo sostienen: cada modelo se compara columna por columna contra su tabla; las convenciones (nombres, llaves, restricciones, columnas comunes, disparadores, cero índices adicionales) se revisan leyendo el catálogo de PostgreSQL; y las de aislamiento corren con el usuario de la API contra la base real.

## 4. Llaves UUIDv7

- En el servidor: `uuid.uuid7()` de Python 3.14 al crear un registro, o `uuidv7()` de PostgreSQL 18 dentro de la base.
- En los clientes: la app genera su UUIDv7 al crear el registro, incluso sin conexión, y lo envía como `id`. La API lo acepta al crear y no permite cambiarlo después.
- Al ser ordenables por tiempo, ordenar por la llave es ordenar por creación, sin índices extra.

## 5. Cifrado en dos capas

- Biblioteca: `cryptography`. AES-256-GCM en ambas capas, con un valor aleatorio distinto en cada cifrado.
- Primera capa: una llave derivada (HKDF-SHA256) de la llave maestra `COMPANION_LLAVE_MAESTRA`, que solo vive en la variable de entorno. Sin ella la API no arranca.
- Segunda capa: la llave de rotación vigente de `sis_llave_cifrado`, guardada envuelta con otra llave derivada de la maestra.
- Cada dato queda atado a su tabla, columna y registro: copiarlo a otra fila se detecta al descifrar.
- Búsqueda por igualdad con una huella HMAC-SHA256 (`<dato>_huella`), que no cambia al rotar.
- Un módulo no cifra a mano: declara un `EncryptedText` en su modelo.
- Rotación: `python manage.py rotate_keys` (o la tarea diaria) crea la llave nueva, vuelve a cifrar todo por lotes, negocio por negocio, y retira la anterior. Si se interrumpe, continúa donde se quedó.

**Un dispositivo sin conexión y un dato sensible.** Las columnas `_cifrado` y `_huella` nunca bajan a los dispositivos: el usuario de replicación no tiene permiso de leerlas. Cuando un dispositivo captura un dato sensible sin conexión (el teléfono de un cliente), lo guarda en su base local cifrada y lo sube por HTTPS en su cola de operaciones; el servidor lo cifra con las dos capas al recibirlo. Se implementa en la Fase 8.

## 6. La guarda contra mezclas y la base de pytest

- La API no arranca si el nombre de la base no termina en `_<entorno>`.
- pytest crea una base temporal llamada `pytest_<aleatorio>_companion_pos_dev`: conserva el sufijo, así que la guarda sigue vigente durante las pruebas. La crea con las migraciones en SQL y la borra al terminar. Nunca toca la base de `dev` ni la de `test`.
- Las pruebas se conectan con el usuario de la API, no con el supervisor.

## 7. Inicio de sesión con Google

Firebase solo da la identidad. La app obtiene un ID token de Firebase y lo cambia en `POST /api/v1/auth/exchange/` por un token de acceso de Mitsu de quince minutos y uno de renovación. El detalle por plataforma está en [adr/0002-login-con-google-por-plataforma.md](adr/0002-login-con-google-por-plataforma.md).

## 8. Entorno local

- Con Docker: `make up` levanta PostgreSQL 18 y Redis (`docker/docker-compose.yml`).
- Sin Docker: cualquier PostgreSQL 18 local sirve; basta apuntar `COMPANION_BD_HOST` y `COMPANION_BD_PUERTO` en `.env.dev` y definir ahí el usuario supervisor.
- `COMPANION_TAREAS_EN_LINEA=si` ejecuta las tareas dentro de la petición, sin Redis ni worker. Sin Celery Beat tampoco corren los barridos: lo que quede pendiente se retoma cuando exista.
