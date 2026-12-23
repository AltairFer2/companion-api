# SUE-01 · Control operativo de sueldos

**Estado:** requisito confirmado por el propietario el 2026-12-22. Sin implementar. No autoriza pagos reales.

**Dónde se trabaja:** Fase 15 de companion-api y de companion-app, en una subfase nueva, la **15.7** (numeración confirmada el 2026-12-23). Va al final para no renumerar las que ya existen, pero se trabaja después de la 15.3 y antes de cerrar las pruebas de la 15.6. Este documento es la única especificación; los dos README enlazan aquí.

## Requisito confirmado

- Registrar el sueldo acordado de cada empleado y su periodo de pago.
- Consultar cuánto corresponde pagar por periodo y cuánto falta.
- Registrar anticipos y aplicarlos a su periodo una sola vez.
- Sumar las comisiones según sus reglas y liquidaciones (15.2), sin pagarlas dos veces.
- Registrar ajustes autorizados, con motivo e historial.
- Registrar los pagos y el saldo por empleado y periodo.
- Ligar los pagos con gastos y caja cuando corresponda, sin duplicar egresos.

Anotar una salida como gasto no sustituye el historial ni el saldo del empleado. Las comisiones ya eran parte de la 15.2: no son un requisito nuevo.

## Criterios de aceptación

- [ ] Por empleado y periodo se ve: sueldo, comisiones por liquidar, ajustes autorizados, anticipos aplicados, pagos y saldo. El saldo coincide con la suma de sus movimientos.
- [ ] Un anticipo aplicado no se descuenta otra vez, ni en ese periodo ni en otro.
- [ ] Una comisión ya pagada no vuelve a entrar en un pago de sueldo, y una liquidada con el sueldo no se puede pagar aparte.
- [ ] Un pago que sale de la caja genera un solo egreso, aunque se consulte desde sueldos, gastos y caja.
- [ ] Un ajuste sin autorización o sin motivo se rechaza.
- [ ] Repetir la misma petición no duplica un pago ni un anticipo.
- [ ] Corregir o anular conserva el registro original.
- [ ] Cada consulta y cada pago respeta los permisos y el aislamiento entre negocios.

## Dependencias

| Qué necesita | Dónde | Qué condiciona |
|--------------|-------|----------------|
| Empleados y puestos | App y API 15.1 | Todo |
| Comisiones y su pago por periodo | App y API 15.2 | Sumar comisiones |
| Gastos | App y API 15.3, con [GAS-01](gas-01-gastos-personales-y-negocio.md) | Ligar el pago a un egreso del negocio |
| Caja | App y API 12.1 y 12.2 | Los pagos que salen de la caja |
| Reportes | App 17.2 y API 17.8 | Consultas por periodo de saldos y pagos |

## Lo que el modelo actual no cubre

Observado en [erd.md](../erd.md), que no se cambió. Se resuelve al diseñar la fase:

- No hay tablas ni columnas para sueldo, periodo, anticipo, ajuste o pago de sueldo.
- `ope_empleado` baja a todos los dispositivos del negocio: el sueldo no debería guardarse ahí. Las comisiones ya están definidas para no salir del servidor.
- Los permisos del módulo `empleados` dan «Ver» a Gerente y Consulta. Ver a un empleado no debería implicar ver su sueldo: hace falta un permiso aparte.

## Decisiones pendientes del propietario

1. Periodicidades admitidas y qué pasa si el sueldo cambia a mitad de un periodo.
2. Cómo entran las comisiones ganadas y cómo se tratan las que ya se pagaron aparte.
3. Reglas de anticipos, ajustes y saldos anteriores.
4. Medios de pago, permisos, autorizaciones y comprobante. También si el empleado puede ver lo suyo.
5. Cómo se corrige o anula sin perder historial ni duplicar movimientos.

## Fuera de alcance

Cálculo fiscal de nómina, retenciones, IMSS y timbrado de recibos. Necesitarían una definición expresa aparte.
