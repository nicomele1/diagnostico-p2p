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

## 2026-12-11 — Minería de procesos: qué corre en DuckDB y qué en pm4py
Para respetar la memoria del equipo, pm4py no carga el log completo.
- **Log completo, en DuckDB (exacto):** variantes (con su peso en volumen y en tiempo), grafo de
  seguimiento directo (DFG) del flujo principal con frecuencias y tiempos, cuellos de botella
  (espera acumulada por transición) y retrabajo. Son conteos y medianas; no requieren pm4py.
- **Muestras, en pm4py:** conformidad por *token-based replay* contra el flujo esperado de cada tipo
  de conciliación, sobre hasta 2.500 ítems maduros por flujo (estratos = flujo; 2-way completo: 420).
  Ítem maduro: creado al menos 100 días antes del fin del log, para que haya tenido tiempo de
  terminar. Selección reproducible: los primeros por un hash fijo del id. Se informa el intervalo
  de confianza del 95 % (Wilson) del % de ítems conformes.
- **Validación cruzada:** el DFG que pm4py descubre sobre 20.000 ítems del flujo principal coincide
  con el DFG exacto de DuckDB: la mayor diferencia en la participación de un arco es 0,36 puntos.

La corrida completa (`make mining`) toma unos 50 s con un pico de unos 1,6 GB de RAM, casi todo del
modelo de KPIs en DuckDB.

## 2026-12-11 — Eventos que no entran en la minería
- Fechas del proveedor (`Vendor creates invoice`, `Vendor creates debit memo`): son la fecha del
  documento que digita el proveedor, no un paso del proceso. Si se incluyen, la misma secuencia del
  CSC se parte en variantes distintas según la fecha que puso el proveedor (por ejemplo, las dos
  variantes más frecuentes del log original difieren solo en eso) y las esperas se miden contra una
  fecha externa. Su efecto se mide aparte en el KPI K10 (regla R1).
- Eventos `SRM:*`: vienen del catálogo de compras SRM (4 % del flujo 3-way con factura después de la
  recepción) y describen la aprobación de la solicitud fuera del alcance del CSC.
- Eventos con fecha anómala, como en el resto del análisis.

## 2026-12-11 — Flujos esperados (modelos de conformidad)
Se escribieron a mano como árboles de proceso de pm4py (`EXPECTED_MODELS` en `src/p2p/mining.py`),
a partir de la descripción oficial de cada tipo de conciliación:
- Todos empiezan en "Crear ítem de OC", con solicitud previa y confirmación del pedido opcionales.
- 3-way, factura antes de la recepción: recepción y registro de factura en cualquier orden, desbloqueo
  de pago opcional y pago. Las entregas parciales repiten el bloque.
- 3-way, factura después de la recepción: igual, pero la factura va después de la recepción. En
  servicios la hoja de entrada de servicio puede ir antes o después de la recepción (al aceptar la
  hoja se contabiliza la recepción); la primera versión del modelo exigía "después" y marcaba como
  desviación un comportamiento normal de SAP.
- 2-way: crear la OC, aprobarla, registrar factura y pagar.
- Consignación: crear la OC y recibir; la factura se liquida fuera de este log.

pm4py ignora en el *replay* las actividades que no están en el modelo, así que se marcan aparte
("Fuera del modelo"): un ítem es conforme solo si el *replay* encaja y todas sus actividades están
en el modelo. "Incompleto" es un ítem maduro que no llegó al final esperado (sin factura o sin pago).

## 2026-12-11 — Licencia de pm4py
pm4py es AGPL v3. Se usa como herramienta de análisis local en el extra opcional `mining` (no se
distribuye ni se ofrece como servicio), y el repositorio es público, así que no hay conflicto.

## 2026-12-11 — La corrida de pagos no es un toque humano
Al preparar las oportunidades apareció que el 100 % de los `Clear Invoice` tiene un usuario
`user_*`. El 86 % lo contabiliza un solo usuario (`user_002`), el 75 % ocurre un jueves y la mediana
es una sola marca de tiempo por usuario y día: es la corrida de pagos de SAP que una persona lanza
cada semana. Se creó el conjunto `scheduled_program` en `config/kpis.yaml`; sus actividades cuentan
como automáticas aunque el usuario sea humano. Efecto en la línea base: K04 pasa de 0,9 % a 3,0 %,
K05 de 12,9 % a 71,4 %, K11 de 80 % a 76 % y K12 se calcula sobre 600 usuarios (antes 607). La meta
de K05 (50 %) estaba anclada en la línea base equivocada y quedaba trivial; se re-ancló en 80 %.
Las demás metas no cambian.

## 2026-12-11 — Cómo se dimensionan las oportunidades
- **Año base 2018.** Es el único año completo del log (251.352 de los 251.734 ítems se crearon en
  2018), así que los volúmenes se leen como anuales.
- **Efecto unitario medido cuando se puede.** Los días ahorrados salen de diferencias de medianas
  observadas (pago con desbloqueo manual frente a automático; ciclo con y sin cambios de precio o
  cantidad). Son asociaciones, no efectos causales: se usan para ordenar, y el piloto debe medirlos.
- **Supuestos explícitos.** El costo por hora (Eurostat) y el interés de demora (Directiva
  2011/7/UE) tienen fuente; los minutos por tarea y las tasas de captura son ilustrativos y están
  marcados así en `config/assumptions.yaml`.
- **Impacto en EUR = horas × costo + interés de demora evitado.** La compensación fija de 40 EUR por
  factura tardía queda fuera del impacto (se informa como exposición máxima) porque rara vez se
  reclama y, sumada, dominaría la priorización.
- **Prioridad = impacto / esfuerzo.** El esfuerzo (1 a 5) es criterio del analista, con su
  justificación escrita junto a cada oportunidad en `src/p2p/opportunities.py`.
- **Cuadrantes de la matriz.** Esfuerzo ≤ 3 e impacto ≥ 150 mil EUR/año: umbrales de presentación,
  no metas. Con la mitad del eje como umbral, la primera oportunidad quedaba como "impacto bajo" por
  la escala que fija la más grande.

## 2026-12-11 — Libro de seguimiento en Excel
- **Se construye desde `reports/tables` y `config/`**, no desde el log: se puede regenerar sin los
  datos crudos (`make excel`) y en CI.
- **Fórmulas reales.** El selector suma numeradores y denominadores con SUMIFS sobre la hoja
  `Datos` (un renglón por KPI, mes y flujo) y divide: así cualquier combinación de mes y flujo da el
  mismo valor que el SQL. Los KPIs que no son una razón (K03 mediana, K11, K12) no son sumables y
  solo aparecen en el Resumen. Nombre, meta y dirección se traen con XLOOKUP desde `Catálogo`.
- **Semáforo con fórmula y formato condicional**, con la misma regla que `sql/11_kpi_status.sql`;
  el estado siempre se escribe como palabra, no solo como color. Los KPIs sin meta tienen el texto
  "sin meta" en el catálogo: un XLOOKUP sobre una celda vacía devuelve 0, que Excel tomaría como meta.
- **Impacto vivo.** En `Oportunidades`, mano de obra = horas × `costo_hora` (nombre definido que
  apunta a `Supuestos`), así el lector puede probar otro costo por hora.
- **Verificación.** LibreOffice 7.4 (el instalado) no tiene XLOOKUP. La prueba
  `test_values_after_recalculation` copia el libro, reemplaza cada XLOOKUP por su equivalente
  INDEX/MATCH, elige mayo de 2018 y el flujo principal, recalcula con LibreOffice y compara contra
  las tablas: semáforos del Resumen, valores del selector e impacto de las oportunidades. Se salta
  si no hay LibreOffice (como en CI).

## 2026-12-11 — BigQuery y Looker Studio
- **Se cargan los datos base y se reconstruyen las vistas en la nube** con el mismo SQL (`sql/`,
  dialecto BigQuery), en lugar de subir las tablas ya calculadas: así BigQuery es una segunda
  implementación del modelo, no una copia. Se suben `events`, `cases`, `kpi_targets` y
  `opportunities` (esta última no sale de SQL).
- **Archivos de menos de 100 MB** (límite de carga local de la consola); `write_parts` divide una
  tabla si hiciera falta. Hoy el más grande pesa 8 MB.
- **Verificación sin BigQuery:** `sqlglot` (dependencia de desarrollo) analiza el SQL de BigQuery y
  lo traduce a DuckDB; la prueba lo corre sobre la muestra y exige los mismos KPIs y semáforos que el
  modelo nativo. La mediana de BigQuery (`APPROX_QUANTILES`) es aproximada: se acepta un 2 % de
  diferencia en K03.
- **Looker Studio no es código**: `looker/BUILD.md` es la especificación para reconstruir el tablero
  (fuentes, campos calculados, gráficos y colores). Las razones se re-agregan como
  `SUM(numerador) / SUM(denominador)` para que los filtros den el valor correcto.

## 2026-12-11 — Informe
- `README.md` es el informe ejecutivo: respuesta corta primero, método y limitaciones al final. Sus
  tablas de KPIs y oportunidades se regeneran con `make report` entre marcadores HTML, y una prueba
  falla si quedaron desactualizadas o si algún documento enlaza un archivo inexistente.
- El enlace al tablero de Looker Studio queda como "pendiente": se publica a mano (ver
  `looker/BUILD.md`).
- `docs/memo.md` (una página, gerencia del CSC) y `docs/action_plan.md` (3 iniciativas) usan los
  mismos números que `docs/oportunidades.md`; los hitos del plan salen de `config/action_plan.yaml`,
  que también alimenta el Excel.
