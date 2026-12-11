# Diagnóstico de desempeño del proceso purchase-to-pay de un CSC

**Tablero en Looker Studio:** _pendiente de publicar_ (ver [`looker/BUILD.md`](looker/BUILD.md)).

## Pregunta de negocio

¿Dónde pierde tiempo y dinero el proceso de compras y pagos de un Centro de Servicios Compartidos
(CSC)? ¿Qué tanto se cumplen los acuerdos de nivel de servicio (ADS)? ¿Qué conviene mejorar o
automatizar primero?

## Respuesta corta

- **No se cumplen los ADS de plazo.** Solo el **64 %** de las facturas se paga dentro de 60 días
  desde su registro (meta 90 %), y el **62 %** de los ítems se paga dentro del ciclo objetivo de su
  flujo (meta 80 %). De registrar una factura a pagarla pasan **38 días** en mediana.
- **El atraso es sobre todo espera, no trabajo.** El **55 %** de las facturas pagadas tarde no tiene
  ninguna actividad entre el registro y el pago: la factura estaba lista y esperó. El **77 %** de los
  pagos sale un jueves, en una corrida semanal. La transición "registrar factura → pagar" acumula el
  **36 %** de toda la espera del flujo principal.
- **El trabajo manual se concentra en desbloqueos, cambios y registro.** El **16 %** de los ítems
  necesita que una persona libere el bloqueo de pago, el **10,5 %** tiene cambios de precio o
  cantidad y solo el **3 %** de los ítems facturados pasa sin ningún toque humano en cuentas por
  pagar. Con retrabajo, el ciclo del flujo principal se alarga **15 días** (mediana).
- **Qué hacer primero:** liberar automáticamente el bloqueo de pago (≈ 203 mil EUR/año, esfuerzo
  bajo) y ordenar el calendario de pagos y los plazos con Tesorería (≈ 193 mil EUR/año en interés de
  demora evitado). El registro de facturas sin intervención es la oportunidad más grande
  (≈ 376 mil EUR/año, 6,5 FTE), pero es un proyecto de varios trimestres.

Memo de una página para la gerencia del CSC: [`docs/memo.md`](docs/memo.md). Plan de acción:
[`docs/action_plan.md`](docs/action_plan.md).

## Contexto: el CSC y el proceso

El registro de eventos del BPI Challenge 2019 cubre las compras de una multinacional de pinturas y
recubrimientos de los Países Bajos: **251.734 ítems de órdenes de compra**, **1,6 millones de
eventos**, 42 actividades, 4 compañías y 1.975 proveedores, casi todo creado en 2018. Cada ítem pasa
por uno de cuatro flujos de conciliación:

| Flujo | Ítems | Qué concilia |
|---|---|---|
| 3-way, factura antes de la recepción | 221.010 | Orden, recepción y factura; la factura puede llegar primero y queda bloqueada |
| 3-way, factura después de la recepción | 15.182 | Orden, recepción y factura; la factura se registra después de la recepción |
| Consignación | 14.498 | Orden y recepción; la factura se liquida fuera de este proceso |
| 2-way | 1.044 | Orden y factura, sin recepción |

El análisis toma el punto de vista del CSC: el equipo de cuentas por pagar que registra, concilia,
desbloquea y paga, y que comparte el ciclo completo con Compras y Tesorería.

## Árbol de KPIs y ADS

Doce KPIs en cuatro dimensiones (oportunidad, eficiencia, calidad y cumplimiento), con definición
formal, fórmula, meta, responsable y frecuencia en [`config/kpis.yaml`](config/kpis.yaml) y su
justificación en [`docs/kpi_tree.md`](docs/kpi_tree.md). Las metas de ADS son propuestas, cada una
anclada en una norma (Directiva 2011/7/UE: 60 días) o en la línea base observada.

<!-- kpi-table:start -->
| KPI | Indicador | Valor | Meta | Estado |
|---|---|---|---|---|
| K01 | Ítems pagados dentro del ciclo objetivo | 62,2 % | ≥ 80,0 % | 🔴 no cumple |
| K02 | Facturas pagadas dentro del ADS | 64,2 % | ≥ 90,0 % | 🔴 no cumple |
| K03 | Días de registro a pago (mediana) | 38,2 días | informativo | — |
| K04 | Procesamiento sin intervención manual (touchless) | 3,0 % | ≥ 20,0 % | 🔴 no cumple |
| K05 | Touchless después del registro de la factura | 71,4 % | ≥ 80,0 % | 🔴 no cumple |
| K06 | Retrabajo por cambios de precio o cantidad | 10,5 % | ≤ 5,0 % | 🔴 no cumple |
| K07 | Desbloqueos de pago manuales | 16,1 % | ≤ 5,0 % | 🔴 no cumple |
| K08 | Cancelaciones | 6,8 % | ≤ 4,0 % | 🔴 no cumple |
| K09 | Primera vez correcta | 83,0 % | ≥ 90,0 % | 🟡 cerca |
| K10 | Casos fuera de política | 1,6 % | ≤ 2,0 % | 🟢 cumple |
| K11 | Concentración de la carga de trabajo | 76,5 % | ≤ 50,0 % | 🔴 no cumple |
| K12 | Productividad por usuario | 36,0 eventos | informativo | — |
<!-- kpi-table:end -->

Semáforo: verde si cumple la meta, amarillo si está a menos del 10 % relativo, rojo en otro caso.
K10 cumple en el total, pero en el flujo 2-way el 58 % de los ítems está fuera de política.

## Hallazgos

### 1. El atraso de pago es espera: plazos y una corrida semanal

| Causa principal de las facturas fuera del ADS | Facturas | % |
|---|---|---|
| Espera sin actividad (plazo o corrida de pago) | 37.779 | 55 % |
| Desbloqueo manual del pago | 11.822 | 17 % |
| Pendiente de pago al cierre del log | 7.142 | 10 % |
| Espera de la recepción de mercancía | 6.930 | 10 % |
| Cambio de precio o cantidad, cancelación, otros | 4.951 | 7 % |

La causa se asigna con una jerarquía sobre los eventos del ítem entre el registro y el pago
([`sql/03_invoice_facts.sql`](sql/03_invoice_facts.sql)). En el grupo más grande la recepción ya
existía al registrar la factura y no ocurrió nada más hasta pagarla. El log no trae condiciones de
pago, así que no distingue entre un plazo pactado de más de 60 días y una corrida de pagos lenta.
Lo que sí muestra es que los pagos salen en lote: el 77 % un jueves y el 86 % contabilizados por un
mismo usuario, que lanza la corrida de pagos.

![Cuellos de botella](reports/figures/03_cuellos_de_botella.png)

### 2. El flujo principal es estándar en su núcleo, con una cola larga

El flujo 3-way con factura antes de la recepción tiene 5.495 variantes, pero 10 cubren el 72 % de
los ítems, y la más frecuente (crear orden → recibir → registrar factura → pagar) es el 36 %. El
grafo de seguimiento directo muestra dónde está la espera: registrar → pagar (37 días en mediana) y
recibir → registrar (10 días). Entre la fecha que pone el proveedor en su factura y el registro en el
CSC pasan 9,5 días en mediana: parte es envío del documento y parte es cola de registro, y el log no
permite separarlas.

![Grafo del flujo principal](reports/figures/02_dfg_flujo_principal.png)

### 3. Conformidad: el 2-way casi nunca sigue el flujo esperado

Contra un modelo esperado por flujo (token-based replay en pm4py sobre muestras estratificadas de
ítems maduros), son conformes el 86 % de los ítems de consignación, el 76 % del flujo principal, el
56 % del 3-way con factura después de la recepción y solo el 7 % del 2-way. En 2-way la aprobación
de la orden llega después de la factura: el 88 % de sus ítems con factura tiene la factura del
proveedor fechada antes de crear la orden (compras regularizadas a posteriori).

![Conformidad por flujo](reports/figures/04_conformidad_por_flujo.png)

### 4. El retrabajo cuesta tiempo de ciclo

Los ítems del flujo principal con retrabajo (cambios de precio o cantidad, cancelaciones,
bloqueos) tardan 89 días en mediana hasta el primer pago, frente a 73 sin retrabajo. Los cambios de
cantidad son la desviación más común después de los ítems que no terminan.

![Retrabajo y ciclo](reports/figures/06_retrabajo_ciclo.png)

### 5. La carga está concentrada

El 10 % de los usuarios hace el 76 % de los eventos humanos (meta de alerta: 50 %). Es un riesgo de
continuidad: vacaciones o rotación de pocas personas afectan todo el proceso.

## Oportunidades priorizadas

Volúmenes medidos en 2018; ahorros con los supuestos de
[`config/assumptions.yaml`](config/assumptions.yaml): costo por hora de Eurostat (35,9 EUR), interés
de demora de la Directiva 2011/7/UE (8 % anual) y minutos por tarea y tasas de captura
**ilustrativos**. Detalle, cálculo y riesgos de cada una en
[`docs/oportunidades.md`](docs/oportunidades.md).

<!-- opportunities-table:start -->
| Prioridad | Oportunidad | Tipo | Horas/año | Días ahorrados/año | Impacto anual | Esfuerzo (1-5) |
|---|---|---|---|---|---|---|
| 1 | O1 · Liberación automática del bloqueo de pago | Automatización | 2.287 (1,4 FTE) | 322.899 días-factura de pago | 203 mil EUR | 2 |
| 2 | O4 · Registro de facturas sin intervención | Automatización | 10.464 (6,5 FTE) | 789.070 días-factura de registro | 376 mil EUR | 5 |
| 3 | O2 · Calendario de pagos y plazos alineados con el ADS | Política | — | 467.303 días-factura de atraso | 193 mil EUR | 3 |
| 4 | O3 · Orden de compra correcta a la primera | Proceso y datos maestros | 4.139 (2,6 FTE) | 194.002 días-ítem de ciclo | 171 mil EUR | 3 |
| 5 | O5 · Sin orden no hay pago | Política y control | 928 (0,6 FTE) | — | 33 mil EUR | 2 |
| | **Total** | | 17.818 | | **976 mil EUR** | |
<!-- opportunities-table:end -->

![Matriz impacto–esfuerzo](reports/figures/07_matriz_impacto_esfuerzo.png)

## Tablero

- **Looker Studio** (Resumen ejecutivo, Cumplimiento de ADS, Oportunidades): _enlace pendiente_.
  Se construye sobre BigQuery siguiendo [`bigquery/LOAD.md`](bigquery/LOAD.md) y
  [`looker/BUILD.md`](looker/BUILD.md).
- **Libro de seguimiento en Excel:** [`reports/seguimiento_p2p.xlsx`](reports/seguimiento_p2p.xlsx).
  Resumen con semáforos, selector por mes y flujo (SUMIFS y XLOOKUP), oportunidades con impacto
  recalculable, plan de acción con cronograma y hoja de supuestos.

## Cómo se construyó

| Paso | Qué | Dónde |
|---|---|---|
| Datos | El XES (728 MB) se convierte a parquet de forma incremental (pico de 261 MB de RAM) y se valida contra las cifras oficiales | [`src/p2p/extract.py`](src/p2p/extract.py), [`src/p2p/validate.py`](src/p2p/validate.py) |
| KPIs | SQL portable (DuckDB local, BigQuery en la nube) con macros para las diferencias de dialecto | [`sql/`](sql/), [`src/p2p/sqlrender.py`](src/p2p/sqlrender.py) |
| Minería de procesos | Variantes, grafo, cuellos de botella y retrabajo exactos en DuckDB; conformidad con pm4py sobre muestras estratificadas | [`src/p2p/mining.py`](src/p2p/mining.py) |
| Oportunidades | Evidencia del log × supuestos con fuente o ilustrativos | [`src/p2p/opportunities.py`](src/p2p/opportunities.py) |
| Entregables | Excel con fórmulas vivas, exportación a BigQuery, guía de Looker Studio | [`src/p2p/excel.py`](src/p2p/excel.py), [`src/p2p/bq_export.py`](src/p2p/bq_export.py) |

Cada decisión de medición está anotada en [`docs/decisions.md`](docs/decisions.md). Las pruebas
(`pytest`) verifican los KPIs sobre un log armado a mano con resultados calculables, recalculan el
Excel en LibreOffice y comparan el SQL de BigQuery (traducido con sqlglot) contra DuckDB.

## Limitaciones

- **Sin condiciones de pago ni fechas de vencimiento.** El ADS de 60 días es una norma de referencia,
  no el plazo pactado con cada proveedor. La "espera sin actividad" puede incluir plazos legítimos.
- **Factura y pago no están enlazados en el log.** Se asocia cada registro con el siguiente pago del
  mismo ítem; es exacto con una factura por ítem (80 % de los casos) y aproximado con varias.
- **Asociación, no causalidad.** Las diferencias de días (desbloqueo manual frente a automático, con
  y sin retrabajo) ordenan las oportunidades; un piloto debe medir el efecto real.
- **Supuestos ilustrativos.** Minutos por tarea y tasas de captura no salen del log; están marcados
  y se pueden cambiar en un solo archivo.
- **El campo de usuario no siempre es una persona.** La corrida de pagos aparece con usuario humano;
  se trató como automática (ver [`docs/decisions.md`](docs/decisions.md)).
- **Un año.** El log cubre casi solo 2018; no hay estacionalidad comparable entre años.
- **Datos anonimizados.** Compañías, proveedores y usuarios son identificadores sin nombre.

## Cómo reproducirlo

Requiere Python 3.11+ y unos 1,5 GB libres durante la descarga.

```bash
make setup          # entorno e instalación (incluye pm4py)
make data           # descarga el XES, lo convierte a parquet, lo valida y borra el XES
make kpis           # modelo de KPIs → reports/tables, data/processed/kpi
make mining         # minería de procesos → reports/figures, reports/tables
make opportunities  # oportunidades y matriz impacto–esfuerzo
make excel          # reports/seguimiento_p2p.xlsx
make bq-export      # archivos y SQL para BigQuery
make report         # actualiza las tablas de este README desde reports/tables
make test           # pruebas (corren sobre data/sample, sin descargar nada)
```

Los datos crudos y procesados no se versionan; `data/sample/` (1.605 ítems) sí, para las pruebas y
la integración continua.

## Datos, licencia y cita

**BPI Challenge 2019** (registro de eventos real de compras y pagos de una multinacional), licencia
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

> van Dongen, Boudewijn (2019). *BPI Challenge 2019*. 4TU.ResearchData. Dataset.
> https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1

Detalles de descarga, tamaño y MD5 en [`data/raw/SOURCES.md`](data/raw/SOURCES.md).
