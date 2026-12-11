# Tablero en Looker Studio

Cómo armar el tablero de tres páginas sobre el dataset `p2p` de BigQuery (`bigquery/LOAD.md`).
Looker Studio no se versiona como código: esta guía es la especificación para reconstruirlo.
Toma alrededor de una hora.

**Páginas:** 1. Resumen ejecutivo · 2. Cumplimiento de ADS · 3. Oportunidades.

## 0. Fuentes de datos

En <https://lookerstudio.google.com> → **Crear → Fuente de datos → BigQuery** → proyecto → `p2p`.
Crear una fuente por tabla (si se materializaron las vistas, usar las tablas `_t`):

| Fuente | Tabla | Para qué |
|---|---|---|
| `KPI estado` | `kpi_status` | Valores, metas y semáforos de los 12 KPIs, por corte |
| `KPI mes y flujo` | `kpi_values` | Razones por mes y flujo, re-agregables con filtros |
| `Pareto de atrasos` | `late_invoice_pareto` | Causas de las facturas fuera del ADS |
| `Ciclo` | `cycle_stats` | Medianas y P90 de ciclo y de días a pago por flujo |
| `Oportunidades` | `opportunities` | Las 5 oportunidades priorizadas |

### Campos calculados

En `KPI mes y flujo` (para que cualquier filtro dé el valor correcto, se suma numerador y
denominador y luego se divide; nunca se promedian porcentajes):

```
Valor KPI      = SUM(numerator) / SUM(denominator)          tipo: Porcentaje
Meta ADS       = CASE kpi_id
                   WHEN "K01" THEN 0.80 WHEN "K02" THEN 0.90 WHEN "K04" THEN 0.20
                   WHEN "K05" THEN 0.80 WHEN "K06" THEN 0.05 WHEN "K07" THEN 0.05
                   WHEN "K08" THEN 0.04 WHEN "K09" THEN 0.90 WHEN "K10" THEN 0.02
                 END                                        (de config/assumptions.yaml)
Flujo          = CASE flow
                   WHEN "3-way match, invoice before GR" THEN "3-way, factura antes de la recepción"
                   WHEN "3-way match, invoice after GR" THEN "3-way, factura después de la recepción"
                   WHEN "2-way match" THEN "2-way"
                   WHEN "Consignment" THEN "Consignación"
                 END
```

En `KPI estado`:

```
Estado         = CASE status WHEN "verde" THEN "● Cumple" WHEN "amarillo" THEN "● Cerca"
                   WHEN "rojo" THEN "● No cumple" ELSE "Informativo" END
Valor mostrado = CASE WHEN kpi_id IN ("K03", "K12") THEN CONCAT(CAST(ROUND(value, 1) AS TEXT), "")
                   ELSE CONCAT(CAST(ROUND(value * 100, 1) AS TEXT), " %") END
```

En `Pareto de atrasos`: `Participación = SUM(invoices) / SUM(invoices)` con
"Cálculo de comparación → Porcentaje del total", o usar directamente `share` y `cumulative_share`.

### Estilo

**Tema y diseño → Personalizar.** Fondo blanco, texto `#191919`, texto secundario `#666666`,
cuadrícula `#e6e6e6`. Colores de serie en este orden fijo: `#257de0` (azul, valor), `#f47230`
(naranja, segunda serie o referencia), `#00b894` (aqua). Los colores de semáforo se reservan para el
estado y siempre acompañan la palabra:
verde `#c6efce` / texto `#006100`, amarillo `#ffeb9c` / `#7f6000`, rojo `#ffc7ce` / `#9c0006`.
Formato de números: configuración regional Español; porcentajes con un decimal.

## Página 1 · Resumen ejecutivo

Pregunta: ¿cumplimos los acuerdos de servicio y dónde estamos peor?

- **Filtro de página:** `KPI estado`, `cut = "total"`.
- **Encabezado (texto):** "Diagnóstico P2P · BPI Challenge 2019 · ítems creados en 2018".
- **4 cuadros de resultados** (fuente `KPI estado`, filtro por `kpi_id`), métrica `value`:
  - K02 Facturas pagadas dentro del ADS (formato %; comparar con meta 90 %).
  - K01 Ítems pagados dentro del ciclo objetivo (meta 80 %).
  - K04 Touchless (meta 20 %).
  - K07 Desbloqueos de pago manuales (meta ≤ 5 %).
- **Tabla de los 12 KPIs:** dimensiones `kpi_id`, `kpi_name`, `dimension`, `Valor mostrado`,
  `target`, `Estado`. Formato condicional sobre `Estado`: fondo según los colores de semáforo de
  arriba. Ordenar por `kpi_id`.
- **Serie temporal K01 y K02 por mes:** fuente `KPI mes y flujo`, dimensión `month`, desglose
  `kpi_id` filtrado a K01 y K02, métrica `Valor KPI`. Línea de referencia constante en 0,90
  (punteada, gris) con etiqueta "ADS K02". Los últimos meses no aparecen: sus ítems y facturas aún
  no cumplen el plazo de observación (cohorte madura, ver `docs/kpi_tree.md`).
- **Texto con tres hallazgos** (de `README.md`): el 64 % de las facturas se paga dentro de 60 días;
  el 55 % de los atrasos son esperas sin ninguna actividad (corrida semanal de pagos); el 16 % de los
  ítems necesita un desbloqueo manual.

## Página 2 · Cumplimiento de ADS

Pregunta: ¿qué flujos y meses incumplen, y por qué?

- **Controles (arriba, en una fila):** lista desplegable `month` y lista desplegable `Flujo`, ambos
  sobre `KPI mes y flujo`; selector de KPI (`kpi_id`, valor predeterminado K02).
- **Barras horizontales por flujo:** dimensión `Flujo`, métrica `Valor KPI`, línea de referencia =
  meta (campo `Meta ADS` como métrica de referencia o línea constante). Una sola serie, azul.
- **Serie temporal del KPI elegido por mes**, desglosada por `Flujo` (máximo 4 series; leyenda
  arriba).
- **Pareto de causas** (fuente `Pareto de atrasos`): barras horizontales de `share`, dimensión
  `late_cause` ordenada por `invoices` descendente, con etiquetas de datos. Al lado, una tabla con
  `late_cause`, `invoices` y `cumulative_share`. No usar un gráfico combinado de dos ejes: el
  acumulado va en la tabla. Control de lista `flow_cut` (predeterminado "Total").
- **Tabla de ciclo** (fuente `Ciclo`): `flow`, `cycle_median_days`, `cycle_p90_days`,
  `pay_median_days`, `pay_p90_days`, con un decimal.

## Página 3 · Oportunidades

Pregunta: ¿qué conviene mejorar o automatizar primero?

- **Cuadros de resultados:** suma de `impact_eur` (EUR/año), suma de `hours` y suma de `fte`.
- **Gráfico de dispersión impacto–esfuerzo:** dimensión `name`, eje X `effort`, eje Y `impact_eur`,
  tamaño de burbuja `days`. Mostrar etiquetas de datos. Ejes desde 0; X de 1 a 5.
- **Tabla de oportunidades:** `priority`, `id`, `name`, `kind`, `kpis`, `volume`, `volume_unit`,
  `hours`, `days`, `days_unit`, `impact_eur`, `effort`, ordenada por `priority`. Barras dentro de la
  celda para `impact_eur`.
- **Nota al pie (texto):** "Volúmenes medidos en 2018. Supuestos ilustrativos marcados en
  `config/assumptions.yaml`; impacto = horas × 35,9 EUR/h + interés de demora evitado."

## Publicar

**Compartir → Administrar acceso → Cualquier persona con el vínculo puede ver.** Copiar el vínculo
en `README.md`, en la línea "Tablero en Looker Studio".
