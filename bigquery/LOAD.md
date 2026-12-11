# Cargar el modelo en BigQuery (sandbox)

Guía para montar el modelo de KPIs en BigQuery desde la consola web, sin tarjeta de crédito
(BigQuery sandbox) y sin instalar nada. Toma unos 15 minutos. El resultado es el dataset `p2p` con
cuatro tablas cargadas y las diez vistas del modelo, que usa el tablero de Looker Studio
(`looker/BUILD.md`).

## 0. Preparar los archivos (en el equipo local)

```bash
make data        # si no existe data/processed/ (descarga y convierte el log, ~3 min)
make kpis        # tablas de KPIs
make opportunities
make bq-export   # escribe bigquery/export/ y bigquery/sql/
```

`make bq-export` deja en `bigquery/export/`:

| Archivo | Tabla en BigQuery | Filas | Tamaño |
|---|---|---|---|
| `events.parquet` | `p2p.events` | 1.595.923 | ~8 MB |
| `cases.parquet` | `p2p.cases` | 251.734 | ~1,4 MB |
| `kpi_targets.parquet` | `p2p.kpi_targets` | 12 | < 1 MB |
| `opportunities.parquet` | `p2p.opportunities` | 5 | < 1 MB |

Cada archivo queda por debajo de 100 MB, el límite de carga desde el equipo en la consola. Si una
tabla supera ese tamaño, se parte en `nombre_000.parquet`, `nombre_001.parquet`… y se cargan todas
en la misma tabla (paso 3, opción "Agregar a la tabla"). Los esquemas están en `bigquery/schemas/`.

## 1. Crear el proyecto con el sandbox

1. Entrar a <https://console.cloud.google.com/bigquery> con una cuenta de Google.
2. Aceptar los términos y crear un proyecto (por ejemplo, `diagnostico-p2p`). Sin cuenta de
   facturación, el proyecto queda en modo sandbox: 10 GB de almacenamiento y 1 TB de consultas al
   mes gratis. Este modelo usa menos de 50 MB y cada consulta lee menos de 200 MB.
3. **Límite del sandbox:** las tablas vencen a los 60 días. Para renovarlas, repetir el paso 3.

## 2. Crear el dataset

1. En el panel **Explorador**, junto al proyecto, ⋮ → **Crear conjunto de datos**.
2. ID del conjunto de datos: `p2p` (las vistas lo usan con ese nombre).
3. Ubicación: **Multirregión UE** (el log es de una empresa europea). Cualquier ubicación sirve,
   pero Looker Studio y las consultas deben usar la misma.
4. **Crear conjunto de datos**.

## 3. Cargar las cuatro tablas

Para cada archivo de la tabla del paso 0:

1. En el dataset `p2p`, ⋮ → **Crear tabla**.
2. Crear tabla desde: **Subir**. Seleccionar el archivo. Formato: **Parquet**.
3. Tabla: el nombre de la columna "Tabla en BigQuery" sin `p2p.` (`events`, `cases`,
   `kpi_targets`, `opportunities`).
4. Esquema: se detecta del archivo Parquet. Debe coincidir con `bigquery/schemas/<tabla>.json`
   (en `events`, `timestamp` debe quedar como `TIMESTAMP`).
5. **Crear tabla**.

## 4. Crear las vistas del modelo

1. **Redactar consulta nueva** (botón +).
2. Pegar el contenido completo de `bigquery/sql/all_views.sql`. Es el mismo SQL de `sql/`,
   traducido a BigQuery por `make bq-export`; crea las 10 vistas en orden de dependencia.
3. **Ejecutar**. La consola corre el script sentencia por sentencia; al terminar deben aparecer en
   `p2p`: `events_clean`, `case_facts`, `invoice_facts`, `kpi_observations`, `kpi_values`,
   `late_invoice_pareto`, `user_workload`, `workload_concentration`, `cycle_stats`, `kpi_status`.

Si se prefiere ir de a una, los archivos sueltos están en `bigquery/sql/` con el mismo orden.

## 5. Verificar

```sql
SELECT
  (SELECT COUNT(*) FROM p2p.events) AS eventos,            -- 1.595.923
  (SELECT COUNT(*) FROM p2p.cases) AS casos,               -- 251.734
  (SELECT COUNT(DISTINCT activity) FROM p2p.events) AS actividades;  -- 42

SELECT kpi_id, kpi_name, ROUND(value, 4) AS valor, target, status
FROM p2p.kpi_status
WHERE cut = 'total'
ORDER BY kpi_id;
```

Los valores deben coincidir con `reports/tables/kpi_resumen.csv` (por ejemplo, K02 = 0,6420 y
K07 = 0,1613). La única diferencia esperable es K03 (mediana de días de registro a pago): BigQuery
calcula la mediana con `APPROX_QUANTILES`, así que puede diferir en unas décimas de día.

## 6. (Opcional) Materializar las vistas para el tablero

Las vistas se recalculan en cada consulta. Para que Looker Studio responda más rápido, se pueden
guardar como tablas:

```sql
CREATE OR REPLACE TABLE p2p.kpi_status_t AS SELECT * FROM p2p.kpi_status;
CREATE OR REPLACE TABLE p2p.kpi_values_t AS SELECT * FROM p2p.kpi_values;
CREATE OR REPLACE TABLE p2p.late_invoice_pareto_t AS SELECT * FROM p2p.late_invoice_pareto;
CREATE OR REPLACE TABLE p2p.cycle_stats_t AS SELECT * FROM p2p.cycle_stats;
```

Y en Looker Studio usar las tablas `_t` en lugar de las vistas. Hay que volver a ejecutarlas si se
recargan los datos.

## Cómo se verificó este SQL sin BigQuery

El proyecto no tiene acceso a BigQuery en sus pruebas automáticas. `tests/test_bigquery.py` analiza
cada vista con el dialecto BigQuery de `sqlglot`, la traduce a DuckDB, la ejecuta sobre la muestra y
comprueba que los KPIs y semáforos coinciden con el modelo nativo de DuckDB.
