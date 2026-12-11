# Oportunidades de mejora del proceso purchase-to-pay

Cinco oportunidades, priorizadas por impacto anual estimado dividido por esfuerzo. Los volúmenes
se miden en el log sobre 2018, el único año completo, así que se leen "por año". Los ahorros
combinan esos volúmenes con los supuestos de `config/assumptions.yaml` (secciones `costs` y
`opportunities`). Los marcados como **ilustrativos** sirven para ordenar las opciones, no como
compromiso: antes de aprobar un caso de negocio hay que validarlos con el CSC.

Los números se generan con `make opportunities` (`src/p2p/opportunities.py`) y quedan en
`reports/tables/oportunidades.csv` y `reports/tables/oportunidades_evidencia.csv`.

## Resumen

| Prioridad | Oportunidad | Tipo | Volumen anual | Horas ahorradas | Días ahorrados | Impacto anual | Esfuerzo |
|---|---|---|---|---|---|---|---|
| 1 | O1 · Liberación automática del bloqueo de pago | Automatización | 39.201 desbloqueos manuales | 2.287 h (1,4 FTE) | 322.899 días-factura de pago | 203 mil EUR | 2 |
| 2 | O4 · Registro de facturas sin intervención | Automatización | 209.285 registros manuales | 10.464 h (6,5 FTE) | 789.070 días-factura de registro | 376 mil EUR | 5 |
| 3 | O2 · Calendario de pagos y plazos alineados con el ADS | Política | 37.779 facturas tardías sin actividad | — | 467.303 días-factura de atraso | 193 mil EUR | 3 |
| 4 | O3 · Orden de compra correcta a la primera | Proceso y datos maestros | 33.111 cambios de precio o cantidad | 4.139 h (2,6 FTE) | 194.002 días-ítem de ciclo | 171 mil EUR | 3 |
| 5 | O5 · Sin orden no hay pago | Política y control | 3.529 órdenes a posteriori | 928 h (0,6 FTE) | — | 33 mil EUR | 2 |

**Cómo se calcula el impacto:** horas de analista ahorradas × 35,9 EUR/h (costo laboral por hora en
los Países Bajos en 2018, Eurostat), más el interés legal de demora evitado (8 % anual sobre el monto
de la factura por cada día después de los 60 del ADS, Directiva 2011/7/UE). Un FTE son 1.600 horas
productivas al año. La compensación fija de 40 EUR por factura tardía se informa aparte como
exposición máxima (2,0 millones de EUR en las tres causas de atraso) y no entra en el impacto.

**Esfuerzo:** de 1 (configuración, días) a 5 (proyecto de varios trimestres con un proveedor de
software). Es criterio del analista; la justificación de cada puntaje está abajo.

![Matriz impacto–esfuerzo](../reports/figures/07_matriz_impacto_esfuerzo.png)

## O1 · Liberación automática del bloqueo de pago

- **Evidencia.** 40.615 ítems (16,1 %, K07) tuvieron un desbloqueo de pago hecho por una persona.
  Las facturas con desbloqueo manual tardan 55 días en pagarse (mediana) y las que libera el proceso
  automático, 43. El desbloqueo manual es la causa de 11.822 facturas fuera del ADS (17 % de los
  incumplimientos). En el grafo del flujo principal, de "Quitar bloqueo de pago" a "Pagar factura"
  pasan 27,5 días en mediana.
- **Qué hacer.** Reglas de liberación automática en el ERP cuando la recepción está contabilizada y
  la diferencia de precio o cantidad está dentro de una tolerancia acordada. Revisión manual solo
  para lo que queda fuera de la tolerancia.
- **Cálculo.** 70 % de los desbloqueos manuales pasan a automáticos (ilustrativo) × 5 minutos por
  desbloqueo (ilustrativo) = 2.287 h. Días: 12 días menos (55 − 43) en el 70 % de las 38.496
  facturas pagadas con desbloqueo manual. Interés evitado: 70 % de 173 mil EUR = 121 mil EUR.
- **Esfuerzo 2.** El proceso batch ya libera parte de los bloqueos: se trata de ampliar sus reglas.
- **Cuidado.** La diferencia de 12 días es una asociación, no una prueba causal: los bloqueos que
  hoy se liberan a mano pueden ser los más difíciles. El piloto debe medirlo.

## O2 · Calendario de pagos y plazos alineados con el ADS

- **Evidencia.** 37.779 facturas fuera del ADS (55 % de los incumplimientos) no tienen ninguna
  actividad entre el registro y el pago: la factura estaba lista y esperó. La recepción ya estaba
  hecha en todas. El 77 % de los pagos sale un jueves, en una corrida semanal. De registrar a pagar
  pasan 37 días en mediana y es la transición con más espera acumulada (36 % del total del flujo
  principal).
- **Qué hacer.** Con Tesorería: pagar al vencimiento, con dos corridas por semana. Con Compras:
  revisar los proveedores con plazos de más de 60 días. El log no trae condiciones de pago, así que
  primero hay que cruzar estas facturas con el maestro de proveedores.
- **Cálculo.** Se elimina el 50 % de los días de atraso (ilustrativo: parte corresponde a plazos
  pactados legítimos) = 467 mil días-factura. Interés evitado: 50 % de 385 mil EUR = 193 mil EUR.
  No ahorra horas.
- **Esfuerzo 3.** No requiere tecnología, pero sí acuerdos con Tesorería (caja) y con proveedores.
- **Cuidado.** Pagar antes tiene un costo de caja que este diagnóstico no mide. Si la empresa estira
  los plazos a propósito, la oportunidad es formalizar el plazo en el contrato, no pagar antes.

## O3 · Orden de compra correcta a la primera

- **Evidencia.** 26.481 ítems (10,5 %, K06) tuvieron al menos un cambio de precio o cantidad, con
  33.111 cambios hechos por personas. Su ciclo es de 93 días (mediana) frente a 73 sin cambios. Es
  la desviación más común del flujo principal después de los ítems que no terminan (7,6 % de la
  muestra de conformidad).
- **Qué hacer.** Precios de contrato y catálogo cargados en el ERP, validación de cantidades al
  crear la orden y tolerancias de conciliación. Tablero de cambios por comprador y proveedor.
- **Cálculo.** Se evita el 50 % de los cambios (ilustrativo; coincide con la meta de K06: de 10,5 %
  a 5 %) × 15 minutos por cambio (ilustrativo) = 4.139 h. Días: 19 días menos en la mitad de los
  20.012 ítems pagados con cambios. Interés evitado: 22 mil EUR.
- **Esfuerzo 3.** Requiere trabajo conjunto con Compras y limpieza de datos maestros.

## O4 · Registro de facturas sin intervención

- **Evidencia.** 209.285 facturas registradas por una persona en 2018; solo el 3 % de los ítems
  facturados pasa sin ningún toque humano en cuentas por pagar (K04, meta 20 %). Entre la fecha de
  la factura del proveedor y su registro pasan 9,5 días (mediana).
- **Qué hacer.** Factura electrónica (o captura con OCR) y contabilización automática de las que
  concilian con la orden y la recepción.
- **Cálculo.** 50 % de los registros pasan a automáticos (ilustrativo) × 6 minutos por registro
  (ilustrativo) = 10.464 h, unos 6,5 FTE. Días: el registro pasa de 9,5 a 2 días (ilustrativo) en
  esas facturas.
- **Esfuerzo 5.** Proyecto con proveedor de software, integración con el ERP y adopción por parte
  de los proveedores. Es la oportunidad más grande en horas, pero no se paga en el primer año.
- **Cuidado.** Parte del retraso del registro puede ser el correo o el envío del proveedor, que la
  factura electrónica también resuelve, pero que el log no distingue.

## O5 · Sin orden no hay pago

- **Evidencia.** 3.529 ítems tienen la factura del proveedor fechada antes de crear la orden (regla
  R1 de K10). En el flujo 2-way son el 88 % de los ítems con factura (58 % de todos los ítems del
  flujo, K10), y solo el 7 % de los ítems maduros de ese flujo sigue el proceso esperado (la
  aprobación de la orden llega después).
- **Qué hacer.** Política "sin orden no hay pago" comunicada a proveedores y a las áreas que compran,
  con devolución de las facturas sin orden previa y una excepción documentada para urgencias.
- **Cálculo.** Se evita el 80 % de los cambios de aprobación de órdenes creadas a posteriori
  (ilustrativo) × 10 minutos (ilustrativo) = 928 h. El beneficio principal es de control, no de
  costo: cada orden a posteriori es una compra sin aprobación previa.
- **Esfuerzo 2.** El sistema ya impide registrar facturas antes de la orden (R2 = 0); falta la
  política y su comunicación.

## Lo que no entró

- **Concentración de la carga (K11 = 76 %).** El 10 % de los usuarios hace tres cuartos de los
  eventos humanos. Es un riesgo de continuidad (vacaciones, rotación), no un ahorro, y se trata en el
  plan de acción como entrenamiento cruzado.
- **Ítems que no terminan.** El 9,5 % de los ítems maduros del flujo principal y el 25 % del 3-way
  con factura después de la recepción no llegan al pago. Puede ser normal (órdenes abiertas,
  servicios que se facturan después) y requiere revisar la antigüedad de las órdenes abiertas antes
  de convertirlo en una oportunidad.
