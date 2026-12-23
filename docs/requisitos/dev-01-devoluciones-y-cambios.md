# DEV-01 · Devoluciones y cambios desde el móvil

**Estado:** requisito confirmado por el propietario el 2026-12-22. Sin implementar. No autoriza cobros, reembolsos ni envíos reales.

**Dónde se trabaja:** subfase 12.3 de companion-api y de companion-app. Este documento es la única especificación; los dos README enlazan aquí.

## Problema

En un cambio de calzado se tomó como precio del producto devuelto el que recordaba el cliente ($400). Después se identificó como de $300: el reemplazo de $400 dejaba $100 por cobrar. Hubo consultas repetidas, búsqueda del ticket, captura manual e impresiones de más, y la clienta se fue sin comprobante. El ejemplo describe el problema; no acredita cuánto se pagó en esa venta.

## Requisito confirmado

1. El vendedor empieza desde su móvil: lee con la cámara el código del producto y elige «Devolución».
2. Se identifica el producto devuelto y se elige «Dinero» o «Cambio».
3. En un cambio, se lee con la cámara el código del producto nuevo.
4. La pantalla muestra con claridad cuánto paga el cliente, que no hay diferencia o que queda un importe a su favor.
5. Al completar la operación, el cliente recibe su comprobante por WhatsApp.
6. Sin recapturas, vueltas entre pantallas ni impresiones innecesarias. Sirve para cualquier giro.

## Criterios de aceptación

- [ ] Con un importe reconocido de $300 y un reemplazo de $400 se muestra «El cliente paga $100». Con importes iguales, «Sin diferencia».
- [ ] Si el reemplazo cuesta menos, se aplica la política que defina el propietario. Mientras no exista, ese caso no se habilita.
- [ ] La devolución queda ligada a la venta original y a su partida. El importe reconocido sale de esa partida, con sus descuentos y sus devoluciones anteriores: no del precio actual ni del que diga el cliente.
- [ ] No se puede devolver más de lo vendido, tampoco sumando devoluciones parciales.
- [ ] Repetir la misma petición no duplica la devolución, el cobro, el movimiento de caja ni el de inventario.
- [ ] Un artículo dañado no regresa por sí solo a la existencia vendible.
- [ ] El comprobante dice qué se devolvió, qué se entregó, los importes y la diferencia. Se envía solo con la operación completada y con el consentimiento del cliente.
- [ ] Si el envío falla, se reintenta el envío, nunca la operación.
- [ ] Cada paso respeta los permisos y el aislamiento entre negocios.

## Dependencias

| Qué necesita | Dónde | Qué condiciona |
|--------------|-------|----------------|
| Venta registrada y consultable | API Fase 7 (completada); app 6.5 y 6.7 | Todo el flujo |
| Lector de códigos | App 6.4 | Leer con la cámara |
| Códigos por variante; talla y color | App y API 10.1 y 10.2 | Reconocer la variante exacta |
| Movimientos de inventario | App y API Fase 11 | El regreso a existencias y la salida del reemplazo |
| Turno y movimientos de caja | App y API 12.1 y 12.2 | El cobro de la diferencia y el reembolso |
| Envío por WhatsApp y consentimiento | API Fase 9 y app Fase 7 | Solo el comprobante. La Fase 12 no depende hoy de la 9 de la API: hay que tenerlas las dos antes de habilitar esta parte |

El código identifica un producto. No demuestra de qué venta salió ni cuánto se pagó.

## Propuestas técnicas, sin aprobar

- Diferencia = total del reemplazo − importe reconocido de la devolución. Positiva, se cobra; cero, sin diferencia; negativa, importe a favor.
- Si hay varias ventas posibles, pedir solo el dato que falta para distinguirlas.
- No imprimir por omisión ni guardar fotos del código.

## Lo que el modelo actual no cubre

Observado en [erd.md](../erd.md), que no se cambió. Se resuelve al diseñar la 12.3:

- `ope_devolucion` guarda la venta de origen y el reembolso, pero no la venta o las partidas del reemplazo.
- `ope_envio_ticket` admite un envío por venta y versión de plantilla: el comprobante de una devolución no cabe sin ampliarlo.
- El estado físico del artículo devuelto no tiene dónde guardarse. Existen los movimientos `devolución` y `merma`.

## Decisiones pendientes del propietario

1. Cómo se localiza la venta original con el mínimo de pasos: ticket, cliente, historial u otra referencia.
2. Qué se hace sin ticket o sin venta localizada.
3. Reemplazo de menor precio: reembolso, saldo a favor u otra política.
4. Medio de reembolso, autorizaciones, plazos y estado que debe tener el producto para volver a existencias.
5. Cantidades, devoluciones parciales y cambios de varias partidas.
6. Alternativa de comprobante para quien no tiene WhatsApp o no dio su consentimiento.
7. Si se permite sin conexión y cuándo se notifica. Aplican las [condiciones pendientes del ADR 0005](../adr/0005-cifrado-de-la-base-local.md#pendientes-que-condicionan-habilitaciones-futuras).
