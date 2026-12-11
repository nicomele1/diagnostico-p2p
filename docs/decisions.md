# Registro de decisiones

## 2026-12-11 — DuckDB fijado en `>=1.1,<2`
Las ruedas de DuckDB 2.x exigen AVX y fallan con "Illegal instruction" en la máquina de desarrollo
(Intel Pentium Silver N6000, sin AVX). DuckDB 1.5 funciona y cubre lo necesario.

## 2026-12-11 — Mapa del proceso sin Graphviz
No está instalado el binario `dot`. Los mapas de proceso (DFG) se dibujan con matplotlib a partir de
las frecuencias y tiempos que calcula pm4py, en lugar de usar su visualizador basado en Graphviz.
Así el proyecto no depende de un binario del sistema.
