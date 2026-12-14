# Reglas para cualquier IA que trabaje en companion-api

Antes de tocar nada lee [README.md](README.md): es el tablero con las fases, las subfases y qué sigue. Lo primero es la base de datos: lee también [docs/convenciones-bd.md](docs/convenciones-bd.md) y [docs/erd.md](docs/erd.md).

## Commits y autoría

- **Ningún commit puede tener como autor ni como coautor a una IA.** Nada de `Co-authored-by`, `Generated-by`, "Generated with ..." ni firmas automáticas, en commits, pull requests o archivos. Si tu herramienta la agrega por defecto, quítala.
- Nunca modifiques `user.name`, `user.email`, claves, firmas, credenciales ni tokens.
- No hagas commit, push, merge, rebase, tags ni pull requests sin instrucción explícita del propietario.
- Mensaje con el formato `TIPO: descripción en español`, con `ADD:`, `MOD:`, `FIX:`, `UPD:` o `DOC:`. El detalle está en el README. No se usa Conventional Commits.
- Commits pequeños y atómicos. Nunca `push --force` sin autorización.
- El repositorio es público: jamás subas secretos, credenciales, archivos `.env` reales ni datos reales de clientes.

## Reglas de código

1. **Reutilizar antes de crear.** Antes de escribir una clase, función o pieza, busca si ya existe una genérica y extiéndela o configúrala.
2. **Cero piezas personalizadas por módulo.** Los módulos declaran configuración (campos, permisos, filtros) y se apoyan en `common/`. Una pieza propia de un módulo solo se permite si no puede expresarse configurando una genérica, y se justifica en el mensaje del commit.
3. **Regla de tres.** Si un fragmento se repite una tercera vez, se extrae a la capa compartida.
4. **Código limpio.** Funciones cortas con una sola responsabilidad, nombres que dicen lo que hacen, sin números mágicos ni código muerto. Los comentarios explican el porqué.
5. **Tipos estrictos.** mypy estricto.
6. **Sin sobreingeniería.** No se agregan capas, patrones ni abstracciones que hoy nadie use.
7. **Seguridad por defecto.** Nunca se confía en el negocio (tenant) que envía el cliente: sale del token. Los secretos van en variables de entorno y el repositorio trae sus `.env.*.example`.
8. **Pruebas.** Cada pieza base genérica lleva pruebas. Cada módulo lleva pruebas de permisos y de aislamiento entre negocios.
9. **Formato automático.** ruff y mypy. El CI falla si algo no pasa.

Además:

- No se agrega una dependencia sin decir por qué se necesita, y las versiones se fijan.
- Un solo archivo de rutas: `config/urls.py`. Ningún módulo tiene su propio `urls.py`.
- Un módulo nunca importa los modelos de otro: usa las funciones públicas de su `services.py` o eventos.
- Los viewsets de módulo son declarativos. Si uno pasa de unas quince líneas, la lógica va a un servicio o sube a `common/`.
- Código en inglés. README, documentación y comentarios en español.

## Reglas de la base de datos

Las dictó el propietario y no se cambian sin que él lo pida. El detalle está en `docs/convenciones-bd.md`.

- Todo en español y en minúsculas: esquemas, tablas, columnas, restricciones y valores guardados.
- Cuatro esquemas: `cat` (catálogos), `sis` (propiedades del sistema), `ope` (operación) y `aud` (bitácora).
- Tablas `<esquema>_<tabla>`. Llave primaria `id_<tabla>_pk`. Llaves foráneas `id_<tabla>_fk`. Restricciones `<tabla>_pk` y `<tabla>_fk<n>`.
- Siempre normalizada. Los estados y tipos son tablas de `cat`.
- Toda tabla lleva `creado_por`, `creado_en`, `actualizado_por` y `actualizado_en`.
- Todo cambio queda en `aud_bitacora` con el usuario y su dirección IP.
- **Nunca se borra.** Se inactiva con `id_estatus_fk`. La conexión de la API no tiene permiso de `DELETE`.
- **Sin índices** hasta que una tabla pase de un millón de registros.
- Tres usuarios de base de datos: supervisor, lectura y actualización, y solo lectura. La API usa el segundo y PowerSync el tercero. Todo por variables de entorno.
- La estructura se escribe en SQL dentro de `migraciones/`, con un archivo numerado por cada commit que cambie la base. Mientras el cambio no tenga commit se sigue editando el mismo archivo; con commit, ya no se edita. Las reglas están en `migraciones/README.md`. No se usan las migraciones automáticas de Django.
- **La información sensible se cifra dos veces**, en la API y antes de guardar: con la llave maestra de la variable de entorno `COMPANION_LLAVE_MAESTRA` y con la llave de rotación vigente de `sis_llave_cifrado`. Un dato cifrado se llama `<dato>_cifrado`. Nunca se guarda un dato sensible en claro, ni la llave maestra en la base, en un archivo o en un registro de errores.
- La bitácora guarda un registro del antes y otro del después de cada cambio. La API los entrega juntos.
- La hora de los servidores es siempre UTC-6.
- La base de `dev` es local. La de `test` vivirá en la nube.

## Lo que no se debe hacer

- No tocar `mitsu_asistente` ni su código hasta que el propietario lo pida.
- No modificar el proyecto de WhatsApp sin un plan aprobado por el propietario.
- No trabajar nada del DWH.
- No dejar un módulo a medias: el objetivo es el sistema completo y funcional, no un esqueleto.
- No agregar facturación electrónica, CFDI ni integración con un PAC.
- No crear scripts ni infraestructura de despliegue.
- No reportar éxito sin haber corrido las pruebas.
