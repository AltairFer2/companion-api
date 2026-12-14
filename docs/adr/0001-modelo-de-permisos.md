# ADR 0001: Modelo de permisos

**Estado:** aceptado (2026-12-13)

## Contexto

Cada negocio tiene personas con distintas responsabilidades. La app trabaja sin conexión, así que debe saber qué puede hacer cada quien sin preguntarle al servidor. Firebase solo da la identidad.

## Decisión

- Un permiso tiene un solo formato: `modulo.recurso.accion`, con las claves en español como se guardan en la base. Ejemplo: `catalogo.producto.inactivar`. No existe la acción "borrar".
- Cada módulo declara sus permisos en su `permissions.py`. El comando `sync_permissions` los carga a `sis_permiso` y actualiza los roles iniciales de cada negocio.
- Cada negocio nace con seis roles de sistema: Propietario, Administrador, Gerente, Cajero, Almacenista y Consulta. No se modifican; un negocio puede crear roles propios con los permisos que elija.
- Una persona tiene **un solo rol por negocio**, que recibe al ser invitada.
- El Propietario recibe todos los permisos. Solo otro propietario puede cambiarlo, y no puede quedarse sin acceso.
- La API comprueba el permiso en cada petición con `HasModulePermission`. Una vista que no declara su módulo y su recurso queda cerrada.
- El rol, sus permisos, la sesión y el dispositivo se leen de la base en cada petición: revocar surte efecto de inmediato.
- La app recibe en el inicio de sesión el resumen de permisos y lo usa para mostrar u ocultar opciones. Es una ayuda visual: la autoridad es siempre la API.

## Consecuencias

- Agregar un permiso es declararlo en el módulo y correr `sync_permissions`.
- Los permisos nunca viajan en custom claims de Firebase ni se confía en lo que diga el cliente.
- Leer los permisos en cada petición cuesta consultas adicionales; se acepta a cambio de la revocación inmediata.
