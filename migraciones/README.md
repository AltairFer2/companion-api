# Migraciones

Aquí vive la estructura de la base de datos, escrita en SQL. Las reglas de la base están en [docs/convenciones-bd.md](../docs/convenciones-bd.md) y el modelo en [docs/erd.md](../docs/erd.md).

Todavía no hay ninguna migración: la primera se escribe en la Fase 3.

## Reglas

1. **Un archivo por cada commit que cambie la base.** Se numeran en orden, con cuatro dígitos y una descripción corta en español: `0001_esquemas_y_usuarios.sql`, `0002_catalogos_base.sql`.
2. **Mientras el cambio no tenga commit, se sigue editando el mismo archivo.** Si ya lo aplicaste en tu base local y necesitas otro cambio, va en ese archivo, no en uno nuevo.
3. **Un archivo con commit ya no se edita.** El siguiente cambio abre el número que sigue.
4. Cada archivo tiene su reversa en `reversa/`, con el mismo nombre. La reversa deshace exactamente lo que hizo el archivo.
5. Las migraciones las aplica el comando del proyecto, con el usuario supervisor, y quedan registradas en `sis_migracion`. No se usan las migraciones automáticas de Django.
6. Una migración nunca borra datos ni tablas sin autorización explícita del propietario.
7. Ningún archivo lleva contraseñas, llaves ni datos reales.

## Cómo saber si toca archivo nuevo

| Situación | Qué hacer |
|-----------|-----------|
| El último archivo numerado ya tiene commit | Crear el archivo con el número que sigue |
| El último archivo numerado todavía no tiene commit | Seguir editando ese archivo |

Para verlo: `git status migraciones/`. Si el último archivo aparece como nuevo o modificado, todavía no tiene commit.

Cuando se edita un archivo que ya se aplicó en la base local, hay que revertirlo y volver a aplicarlo para que la base local quede igual que el archivo.
