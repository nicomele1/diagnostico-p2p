# Plan de acción

Tres iniciativas para los próximos 12 meses, que salen de las oportunidades priorizadas
([`oportunidades.md`](oportunidades.md)). Los hitos, responsables y metas son los mismos de
[`config/action_plan.yaml`](../config/action_plan.yaml), que alimenta la hoja "Plan de acción" del
libro de seguimiento. Los meses son relativos al inicio del plan. Los responsables son roles.

## Resumen

| Iniciativa | Oportunidades | Responsable | KPI que mueve | Meses |
|---|---|---|---|---|
| I1 · Liberación automática del bloqueo de pago | O1 | Líder de Cuentas por Pagar, con TI (ERP) | K07: 16,1 % → ≤ 5 %; K02: 64,2 % → ≥ 90 % | 1–6 |
| I2 · Calendario de pagos y plazos alineados con el ADS | O2 | Tesorería, con el Gerente del CSC | K02: 64,2 % → ≥ 90 %; K03 (informativo) | 1–9 |
| I3 · Orden de compra correcta a la primera y sin orden no hay pago | O3, O5 | Jefe de Compras, con Datos Maestros | K06: 10,5 % → ≤ 5 %; K10 en 2-way: 58 % → ≤ 2 %; K09: 83 % → ≥ 90 % | 1–6 |

K02 depende de I1 e I2 juntas: los desbloqueos manuales explican el 17 % de los atrasos y la espera
sin actividad el 55 %. Ninguna de las dos por sí sola lleva el ADS al 90 %.

## I1 · Liberación automática del bloqueo de pago

**Por qué.** El 16 % de los ítems necesita que una persona libere el bloqueo de pago. Esas facturas
tardan 55 días en pagarse (mediana) frente a 43 cuando el bloqueo lo libera el proceso automático.
Impacto estimado: 2.287 horas al año (1,4 FTE) y 121 mil EUR de interés de demora evitado.

| Mes | Hito |
|---|---|
| 1–2 | Clasificar los motivos de bloqueo de los desbloqueos manuales y acordar tolerancias con Compras |
| 2–4 | Configurar la liberación automática en el ERP y probarla en una compañía piloto |
| 5–6 | Extender a todas las compañías y seguir K07 y K02 cada mes |

**Cómo saber si funciona.** En la compañía piloto, K07 debe bajar en el primer mes completo y los
días de registro a pago de las facturas bloqueadas deben acercarse a los de liberación automática.
Si no bajan, el bloqueo responde a diferencias reales y la palanca es I3.

**Riesgo.** Liberar con una tolerancia demasiado amplia paga diferencias que debían revisarse.
Control Interno aprueba las tolerancias y se audita una muestra mensual.

## I2 · Calendario de pagos y plazos alineados con el ADS

**Por qué.** El 55 % de las facturas pagadas tarde no tiene ninguna actividad entre el registro y el
pago, y el 77 % de los pagos sale un jueves. Impacto estimado: 193 mil EUR de interés de demora
evitado al año y la mitad de los 934 mil días-factura de atraso.

| Mes | Hito |
|---|---|
| 1 | Cruzar las facturas tardías sin actividad con los plazos del maestro de proveedores |
| 2–3 | Acordar con Tesorería pagar al vencimiento con dos corridas por semana y medir el costo de caja |
| 3–9 | Formalizar o renegociar los plazos de más de 60 días con los proveedores principales |

**Cómo saber si funciona.** Tras el mes 3, la mediana de días de registro a pago (K03) baja y la
participación de "espera sin actividad" en el Pareto de atrasos cae.

**Riesgo.** Pagar antes cuesta caja. Si los plazos largos son una decisión de Tesorería, el objetivo
cambia: formalizarlos en contrato y medir el ADS contra el plazo pactado.

## I3 · Orden de compra correcta a la primera y sin orden no hay pago

**Por qué.** El 10,5 % de los ítems tiene cambios de precio o cantidad y su ciclo es 19 días más
largo. En el flujo 2-way, el 58 % de los ítems tiene la factura fechada antes de la orden. Impacto
estimado: 5.067 horas al año (3,2 FTE) y 22 mil EUR de interés de demora evitado.

| Mes | Hito |
|---|---|
| 1–2 | Tablero de cambios de precio y cantidad por comprador y proveedor |
| 2–4 | Publicar la política "sin orden no hay pago" con una excepción documentada para urgencias |
| 3–6 | Cargar precios de contrato y catálogos de los proveedores con más cambios |

**Cómo saber si funciona.** K06 baja en los proveedores con catálogo cargado antes que en el resto;
K10 en 2-way baja desde el mes siguiente a la publicación de la política.

**Riesgo.** Una política sin excepción documentada empuja las compras urgentes fuera del sistema.

## En paralelo: caso de negocio del registro sin intervención (O4)

El Analista de Transformación prepara entre los meses 4 y 6 el caso de negocio de factura
electrónica u OCR con contabilización automática: volumen (209 mil registros manuales al año),
proveedores dispuestos a facturar en formato electrónico, costo de la solución y plan de adopción.
Es la oportunidad más grande (unos 6,5 FTE), pero no se paga en el primer año.

## Seguimiento

- **Mensual:** revisión de los 12 KPIs con el libro `reports/seguimiento_p2p.xlsx` (hojas Resumen y
  Selector) o el tablero de Looker Studio. Responsable: Gerente del CSC.
- **Por hito:** actualizar estado y avance en la hoja "Plan de acción".
- **Al mes 6:** volver a medir con el log del periodo y recalcular las oportunidades con los
  minutos y tasas de captura observados en los pilotos, en lugar de los supuestos ilustrativos.
