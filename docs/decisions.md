# Registro de decisiones

## 2026-12-11 — DuckDB fijado en `>=1.1,<2`
Las ruedas de DuckDB 2.x exigen AVX y fallan con "Illegal instruction" en la máquina de desarrollo
(Intel Pentium Silver N6000, sin AVX). DuckDB 1.5 funciona y cubre lo necesario.

## 2026-12-11 — Mapa del proceso sin Graphviz
No está instalado el binario `dot`. Los mapas de proceso (DFG) se dibujan con matplotlib a partir de
las frecuencias y tiempos que calcula pm4py, en lugar de usar su visualizador basado en Graphviz.
Así el proyecto no depende de un binario del sistema.

## 2026-12-11 — Conversión incremental del XES
El XES (730 MB) se recorre con `lxml.etree.iterparse` traza por traza y se escribe a parquet en lotes
de 20.000 casos: pico de memoria de unos 260 MB y 70 segundos en la máquina de desarrollo. El
resultado (11 MB en parquet con zstd) se valida contra la descripción oficial: 251.734 casos,
1.595.923 eventos, 42 actividades, 607 usuarios humanos, 20 batch y 76.349 documentos. Todo coincide.
Después se borra el XES. Se descargó de la réplica de 4TU porque figshare respondía 504; el MD5 es el
mismo. `make data` intenta figshare primero.

## 2026-12-11 — Fechas anómalas
104 eventos (0,007 %) tienen fechas imposibles: antes de 2017 (1948, 1993, 2001, 2008, 2015, 2016) o
después del último evento registrado por el sistema (2019-01-18). Casi todos son "Vendor creates
invoice" o "Vendor creates debit memo", cuya fecha es la del documento que digita el proveedor, no un
timestamp del sistema. Tratamiento: se conservan en los conteos y se marcan como anómalos; se
excluyen de todo cálculo de tiempos (ciclos, esperas, minería). Las facturas de proveedor de 2017
anteriores a la orden no se marcan: son plausibles y son justamente un caso de interés (fuera de
política).

## 2026-12-11 — Orden de los eventos
Dentro de cada caso los eventos ya vienen ordenados por timestamp en el XES (0 inversiones). Se
conserva la posición original (`event_index`) para desempatar eventos con el mismo timestamp.

## 2026-12-11 — Extracto de muestra
`data/sample` tiene hasta 400 casos por flujo de conciliación (2-way, consignación, 3-way con factura
antes y después de la recepción), elegidos con un hash fijo del id, más 5 casos con fechas anómalas.
Son casos completos. Sirve para pruebas y CI, no para conclusiones.

## 2026-12-11 — Metas de ADS propuestas, ancladas en la línea base o en una norma
El log no trae contratos ni plazos de pago. Las metas son propuestas y cada una dice en qué se apoya:
la Directiva 2011/7/UE (60 días) para el plazo de pago de facturas, el percentil 75 observado para el
ciclo por flujo y una mejora explícita sobre la línea base para calidad y eficiencia. La línea base se
midió antes de fijar las metas, para que no fueran ni triviales ni imposibles.

## 2026-12-11 — Definiciones que afectan a varios KPIs
- Humano / batch / NONE por el prefijo del usuario (`user_`, `batch_`, `NONE`), como indica la
  descripción oficial del conjunto de datos.
- Cohorte madura en los KPIs de plazo, para evitar el sesgo por censura a la derecha.
- Factura ↔ pago: primer `Clear Invoice` posterior del mismo ítem (el log no los enlaza).
- Los desbloqueos de pago hechos por el proceso batch no son retrabajo: son parte del diseño del flujo
  de factura antes de la recepción.

## 2026-12-11 — SQL portable con un renderizador mínimo
Los KPIs viven en `sql/NN_*.sql` y se escriben una sola vez para DuckDB (local) y BigQuery (nube).
Las diferencias de dialecto (diferencia de días, truncar a mes, mediana, tipos, nombres de tabla) se
expresan con macros `{{ ... }}` que `src/p2p/sqlrender.py` traduce. Se eligió esto en lugar de dbt o
sqlglot para no sumar dependencias en un equipo con poco disco. Las macros no se anidan; los
argumentos pueden ser nombres de supuestos (`'log.end_of_log'`), que se resuelven desde
`config/assumptions.yaml`. En BigQuery la mediana es aproximada (`APPROX_QUANTILES`); en DuckDB es
exacta. Una prueba verifica que el SQL de BigQuery no conserve macros ni funciones propias de DuckDB.

## 2026-12-11 — Causa principal de las facturas pagadas fuera del ADS
Cada factura fuera del ADS (o sin pagar al cierre del log) recibe una sola causa, la primera que se
cumple en este orden, según los eventos del ítem entre el registro y el pago:
1. Pendiente de pago (no hay `Clear Invoice` posterior).
2. Factura cancelada y registrada de nuevo.
3. Cambio de precio o cantidad.
4. Espera de la recepción de mercancía.
5. Desbloqueo manual del pago.
6. Bloqueo liberado por proceso automático.
7. Otra actividad intermedia.
8. Espera sin actividad (plazo o corrida de pago).

La última categoría se creó después de mirar los datos: en la primera versión el 59 % de los
incumplimientos quedaba como "sin causa registrada". El 94 % de ellos no tiene ningún evento entre
el registro y el pago, y en todos la recepción de mercancía ya existía al registrar. Es decir, la
factura estaba lista y simplemente esperó: el log no permite distinguir entre un plazo de pago
pactado mayor a 60 días y una corrida de pago lenta (no trae condiciones de pago ni fechas de
vencimiento). Se deja explícito como límite del análisis.

## 2026-12-11 — Facturas 2-way sin pago
En el flujo 2-way hay 695 registros de factura y solo 307 pagos (`Clear Invoice`) en el log. Las
facturas sin pago dominan su Pareto ("Pendiente de pago"). No se corrige: es lo que muestra el log y
el flujo tiene solo 1.044 ítems (0,4 %).
