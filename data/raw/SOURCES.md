# Fuente de datos

**BPI Challenge 2019** — registro de eventos real del proceso de compras y pagos (purchase-to-pay)
de una multinacional de recubrimientos y pinturas con sede en los Países Bajos.

- Autor: van Dongen, Boudewijn (2019). *BPI Challenge 2019*. 4TU.ResearchData. Dataset.
  https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1
- Licencia: **CC BY 4.0** (https://creativecommons.org/licenses/by/4.0/).
- Descripción oficial: https://research.tue.nl/en/datasets/bpi-challenge-2019/
- figshare (API): https://api.figshare.com/v2/articles/12715853 → `BPI_Challenge_2019.xes`,
  728.558.522 bytes, MD5 `4eb909242351193a61e1c15b9c3cc814`.
- Réplica usada (figshare respondía 504 el 2026-12-11):
  https://data.4tu.nl/file/35ed7122-966a-484e-a0e1-749b64e3366d/864493d1-3a58-47f6-ad6f-27f95f995828
  (mismo tamaño y MD5).
- Descargado y convertido el 2026-12-11.

## Qué queda en disco

`make data` descarga el XES, lo convierte a `data/processed/events.parquet` (1.595.923 eventos) y
`data/processed/cases.parquet` (251.734 casos), valida los conteos y **borra el XES**. Nada de esto se
versiona. `data/sample/` (versionado) es un extracto estratificado de unos 1.600 casos para las pruebas
y el CI.
