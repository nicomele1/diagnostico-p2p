# Árbol de KPIs y acuerdos de nivel de servicio (ADS)

Proceso: compras y pagos (purchase-to-pay) operado por un Centro de Servicios Compartidos (CSC).
Datos: BPI Challenge 2019, 251.734 ítems de orden de compra de 2018.
La definición formal y ejecutable de cada KPI está en [`config/kpis.yaml`](../config/kpis.yaml); las
metas, con su justificación, en [`config/assumptions.yaml`](../config/assumptions.yaml).

## Objetivo del CSC

> **Pagar a tiempo, bien a la primera y con el menor esfuerzo manual posible, dentro de la política
> de compras.**

```mermaid
flowchart LR
    O["Objetivo del CSC:<br/>pagar a tiempo, bien a la primera,<br/>con poco esfuerzo manual<br/>y dentro de la política"]
    O --> T[Oportunidad]
    O --> Q[Calidad]
    O --> E[Eficiencia]
    O --> C[Cumplimiento]
    T --> K01["K01 Ítems pagados<br/>dentro del ciclo objetivo"]
    T --> K02["K02 Facturas pagadas<br/>dentro del ADS (60 días)"]
    T --> K03["K03 Días de registro<br/>a pago (mediana)"]
    Q --> K06["K06 Cambios de<br/>precio o cantidad"]
    Q --> K07["K07 Desbloqueos<br/>de pago manuales"]
    Q --> K08["K08 Cancelaciones"]
    Q --> K09["K09 Primera vez correcta"]
    E --> K04["K04 Touchless"]
    E --> K05["K05 Touchless después<br/>del registro"]
    E --> K11["K11 Concentración<br/>de la carga"]
    E --> K12["K12 Productividad<br/>por usuario"]
    C --> K10["K10 Casos fuera<br/>de política"]
```

## Cómo leer el árbol

- **Oportunidad** responde "¿pagamos a tiempo?". Es lo que el proveedor y la tesorería perciben.
- **Calidad** responde "¿lo hicimos bien a la primera?". El retrabajo es la causa más común de los
  retrasos, por eso K06 a K09 explican a K01 y K02.
- **Eficiencia** responde "¿cuánto esfuerzo humano nos cuesta?". Ahí está la palanca de
  automatización.
- **Cumplimiento** responde "¿respetamos la política?". Es un control, no un indicador de servicio,
  y su tolerancia es baja.

## KPIs

| ID | KPI | Dimensión | Fórmula sobre el log (resumen) | Unidad | Meta (ADS propuesto) | Frecuencia | Responsable |
|---|---|---|---|---|---|---|---|
| K01 | Ítems pagados dentro del ciclo objetivo | Oportunidad | primer `Clear Invoice` − `Create Purchase Order Item` ≤ plazo del flujo (3-way: 100 d; 2-way: 30 d) | % de ítems | ≥ 80 % | Mensual | Gerente del CSC |
| K02 | Facturas pagadas dentro del ADS | Oportunidad | `Clear Invoice` siguiente − `Record Invoice Receipt` ≤ 60 d | % de facturas | ≥ 90 % | Semanal / mensual | Líder de Cuentas por Pagar |
| K03 | Días de registro a pago | Oportunidad | mediana de la misma diferencia | días | informativo | Mensual | Líder de Cuentas por Pagar |
| K04 | Touchless | Eficiencia | ítems facturados sin ningún evento humano de cuentas por pagar | % de ítems | ≥ 20 % a 12 meses | Mensual | Analista de Transformación |
| K05 | Touchless después del registro | Eficiencia | ídem, sin contar `Record Invoice Receipt` | % de ítems | ≥ 50 % | Mensual | Analista de Transformación |
| K06 | Cambios de precio o cantidad | Calidad | ítems con `Change Price` o `Change Quantity` | % de ítems | ≤ 5 % | Mensual | Líder de Compras |
| K07 | Desbloqueos de pago manuales | Calidad | ítems con `Remove Payment Block` hecho por una persona | % de ítems | ≤ 5 % | Mensual | Líder de Cuentas por Pagar |
| K08 | Cancelaciones | Calidad | ítems con factura o recepción cancelada, o ítem borrado | % de ítems | ≤ 4 % | Mensual | Líder de Cuentas por Pagar |
| K09 | Primera vez correcta | Calidad | ítems sin ningún evento de retrabajo | % de ítems | ≥ 90 % | Mensual | Gerente del CSC |
| K10 | Casos fuera de política | Cumplimiento | ítems que incumplen R1–R4 (ver abajo) | % de ítems | ≤ 2 % | Mensual | Control Interno |
| K11 | Concentración de la carga | Eficiencia | eventos del 10 % de usuarios con más carga / eventos humanos | % | ≤ 50 % (alerta) | Mensual | Gerente del CSC |
| K12 | Productividad por usuario | Eficiencia | eventos e ítems por usuario humano y mes | eventos/usuario-mes | informativo | Mensual | Gerente del CSC |

Semáforo, igual para todos los KPIs con meta: **verde** si cumple la meta; **amarillo** si está a
menos del 10 % relativo de la meta (por ejemplo, entre 81 % y 90 % cuando la meta es ≥ 90 %); **rojo**
en otro caso.

## Por qué estas metas

No hay contratos ni plazos de pago en el log, así que las metas son **propuestas** para discutir con
el dueño del proceso. Cada una tiene un ancla explícita:

- **K02, 60 días.** La Directiva 2011/7/UE sobre morosidad fija 60 días como plazo máximo usual entre
  empresas, salvo pacto expreso; la empresa opera desde los Países Bajos. El plazo supletorio de 30
  días se reporta como referencia.
- **K01, plazo por flujo.** Es el percentil 75 observado en 2018, redondeado. Pedir que el 80 % de los
  ítems lo cumpla convierte la cola actual en un compromiso alcanzable. El ciclo completo incluye el
  plazo de entrega del proveedor, que el CSC no controla, así que K01 se gestiona junto con Compras.
- **Calidad y eficiencia.** Las metas recortan la línea base observada a la mitad o la llevan a un
  nivel de transformación (K04: de 3 % a 20 %). Son metas de mejora, no estándares externos.
- **Cumplimiento.** Tolerancia baja (2 %), porque cada caso es un riesgo de control.

## Reglas de política (K10)

| Regla | Qué detecta | Por qué importa |
|---|---|---|
| R1 | Factura del proveedor fechada antes de crear el ítem de la orden | Compra hecha antes de la orden: la orden se crea para regularizar (*after-the-fact PO*, *maverick buying*) |
| R2 | Factura registrada antes de crear el ítem de la orden | El sistema debería impedirlo: es un control de que el bloqueo funciona |
| R3 | Pago en un flujo 3-way sin ninguna recepción de mercancía | Se pagó sin evidencia de que se recibió lo comprado |
| R4 | En el flujo 3-way con factura después de la recepción, factura registrada antes de la recepción | Rompe la condición del flujo (verificación basada en la recepción) |

## Decisiones de medición

- **Unidad: el ítem de la orden** (el caso del log). K02 y K03 se miden por factura, porque un ítem
  puede tener varias (alquileres, servicios logísticos).
- **Asociación factura–pago.** El log no enlaza cada factura con su pago. Se toma el primer
  `Clear Invoice` posterior del mismo ítem. Con una factura por ítem (80 % de los casos) es exacto;
  con varias, es una aproximación.
- **Cohorte madura** para K01 y K02: solo se miden ítems y facturas observables durante todo el plazo
  antes del fin del log (18-01-2019). Si no, los casos recientes parecerían rápidos o pendientes por
  falta de observación.
- **Consignación** queda fuera de K01, K02 y K04: por diseño no tiene facturas a nivel de orden.
- **Desbloqueos batch** no son retrabajo: en el flujo de factura antes de la recepción, el bloqueo y
  su liberación automática son parte del diseño. Solo el desbloqueo humano cuenta en K07.
- **La corrida de pagos es automática.** `Clear Invoice` aparece con usuario humano, pero el 86 % lo
  contabiliza un solo usuario, casi siempre los jueves y con una sola marca de tiempo por día: es el
  programa de pagos que una persona lanza. No cuenta como toque humano (K04, K05) ni como carga de
  trabajo (K11, K12). Si se contara, el *touchless* sería 0,9 % y la concentración de la carga 80 %.
