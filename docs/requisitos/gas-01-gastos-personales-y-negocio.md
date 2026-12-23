# GAS-01 · Gastos personales y del negocio

**Estado:** requisito confirmado por el propietario el 2026-12-22. Sin implementar. No autoriza movimientos reales.

**Dónde se trabaja:** subfase 15.3 de companion-api y de companion-app; sus reportes, en la 17.2 de la app y la 17.8 de la API. Este documento es la única especificación; los dos README enlazan aquí.

## Requisito confirmado

- El dueño registra tanto lo que gasta en su casa y vida personal como lo que gasta en el negocio, separados con claridad.
- La captura es sencilla, con una elección visible entre «Personal / Casa» y «Negocio», y guarda fecha, importe, concepto y categoría.
- Los totales se consultan por separado, con filtro de periodo.
- Un gasto personal no cuenta como gasto operativo ni reduce el resultado del negocio.

## Criterios de aceptación

- [ ] Se registra un gasto de cada ámbito y cada uno aparece solo en su total.
- [ ] La despensa familiar pagada con dinero de la caja queda como gasto personal, y la caja refleja la salida. El importe se cuenta una sola vez y el corte cuadra.
- [ ] El resultado operativo del negocio es el mismo con y sin gastos personales registrados.
- [ ] Un retiro del propietario, una aportación o una transferencia no crean por sí solos un gasto.
- [ ] Un empleado sin permiso expreso no ve los gastos personales por ninguna vía: listas, reportes, exportaciones, bitácora ni datos sincronizados en su dispositivo.
- [ ] Se respeta el aislamiento entre negocios.

## Dependencias

| Qué necesita | Dónde | Qué condiciona |
|--------------|-------|----------------|
| Caja | App y API 12.1 y 12.2 | Los gastos que salen de la caja |
| Reportes | App 17.2 y API 17.8 | Los totales por periodo |
| Permisos y titularidad | Se definen en la 15.3 | Habilitar la captura de gastos personales |

## Propuestas técnicas, sin aprobar

- Guardar por separado a qué corresponde el gasto (ámbito) y de dónde salió el dinero (caja u otra cuenta).
- Registrar retiros, aportaciones y transferencias con su propia naturaleza.
- Reutilizar captura, categorías, caja y reportes. No crear un negocio ficticio para representar la casa.

## Lo que el modelo actual no cubre

Observado en [erd.md](../erd.md), que no se cambió. Se resuelve al diseñar la 15.3:

- `ope_gasto` no distingue el ámbito y exige una sucursal, que un gasto personal no tiene.
- `ope_gasto` baja a los dispositivos de la sucursal y `ope_categoria_gasto` a los de todo el negocio. Así, un gasto personal llegaría al equipo de un empleado.
- El permiso de `finanzas` alcanza hoy a Administrador, Gerente y Consulta. No puede ser el que abra los gastos personales.
- La bitácora copia cada registro completo y el Administrador puede verla: también mostraría los gastos personales.

## Decisiones pendientes del propietario

1. Categorías iniciales por ámbito y si se pueden personalizar.
2. Medios y cuentas de origen del dinero.
3. Gastos compartidos entre casa y negocio, como luz o internet: si se reparten y cómo se captura cada parte sin duplicar el total.
4. Si habrá un reporte conjunto, con su desglose. Los totales separados son lo principal.
5. Quién es titular del ámbito personal cuando alguien tiene varios negocios, o un negocio varios propietarios.
