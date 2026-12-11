# Memo · Desempeño del proceso de compras y pagos

**Para:** Gerencia del Centro de Servicios Compartidos\
**Asunto:** dónde perdemos tiempo y dinero en purchase-to-pay, y qué hacer primero\
**Base:** registro de eventos del ERP, 251.734 ítems de órdenes de compra de 2018 (BPI Challenge 2019)

## Lo esencial

**No cumplimos el acuerdo de servicio de pago.** Solo el 64 % de las facturas se paga dentro de 60
días desde su registro; la meta propuesta es 90 %. Una de cada tres facturas sale tarde.

**El atraso es espera, no trabajo.** En el 55 % de las facturas pagadas tarde no pasa nada entre el
registro y el pago: la factura está lista y espera. Los pagos salen en una corrida semanal (el 77 %
un jueves). En el flujo principal, la espera entre registrar y pagar es el 36 % de todo el tiempo
muerto.

**El trabajo manual está en tres tareas.** Liberar bloqueos de pago (16 % de los ítems), corregir
precios y cantidades (10,5 %) y registrar facturas: solo el 3 % de los ítems facturados pasa sin
que nadie del equipo lo toque. Cuando hay retrabajo, el ciclo se alarga 15 días.

**Riesgo de continuidad.** El 10 % de los usuarios hace el 76 % del trabajo.

## Qué proponemos, en orden

| | Iniciativa | Con quién | Impacto estimado | Plazo |
|---|---|---|---|---|
| 1 | **Liberación automática del bloqueo de pago** cuando la recepción está contabilizada y la diferencia está dentro de tolerancia | TI (ERP), Compras | 1,4 FTE y 121 mil EUR de interés de demora evitado al año; facturas con desbloqueo pagadas 12 días antes | 6 meses |
| 2 | **Calendario de pagos y plazos**: pagar al vencimiento con dos corridas por semana y formalizar los plazos de más de 60 días | Tesorería, Compras | 193 mil EUR de interés de demora evitado al año; mitad de los días de atraso sin actividad | 9 meses |
| 3 | **Orden de compra correcta a la primera** y política "sin orden no hay pago" | Compras, Datos Maestros | 3,2 FTE al año; 19 días menos de ciclo en los ítems que hoy se corrigen | 6 meses |

En paralelo, preparar el caso de negocio del **registro de facturas sin intervención** (factura
electrónica u OCR). Es la oportunidad más grande (unos 6,5 FTE al año), pero requiere un proveedor
de software y varios trimestres.

## Qué necesitamos decidir

1. **Tolerancias de liberación automática** (porcentaje y monto) con Compras y Control Interno.
2. **Política de pagos con Tesorería:** si los plazos largos son deliberados (gestión de caja), el
   objetivo es formalizarlos en contrato y medir el ADS contra el plazo pactado, no pagar antes.
3. **Responsable del tablero de seguimiento** y revisión mensual de los 12 KPIs.

## Qué tan firmes son los números

Volúmenes, tiempos y causas salen del log y son reproducibles. Los ahorros usan el costo laboral por
hora de Eurostat y el interés legal de demora de la Directiva 2011/7/UE; los minutos por tarea y el
porcentaje de cada problema que se logra resolver son **supuestos ilustrativos**, marcados como tales
y fáciles de cambiar. El log no trae plazos de pago pactados: parte del atraso puede responder a
plazos legítimos. Las diferencias de días son asociaciones; el piloto de la iniciativa 1 debe
medirlas.

Detalle: `README.md` (informe), `docs/oportunidades.md`, `docs/action_plan.md` y el libro
`reports/seguimiento_p2p.xlsx`.
