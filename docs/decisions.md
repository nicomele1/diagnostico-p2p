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
