# Tiendita 24/7: Cumbre & Bosque (Proyecto Final — Programación IV)

Sistema integral de comercio electrónico y analítica de **Big Data** diseñado para soportar millones de transacciones históricas sin detener la operación continua de ventas. Construido sobre el catálogo de equipamiento outdoor **Cumbre & Bosque**.

---

## Arquitectura Consolidada (Unidades 1 a 4)

* **Unidad 1 — API REST y Cliente Web:** Servidor construido en **FastAPI** con endpoints asíncronos y frontend responsivo en HTML5, CSS3 y JavaScript consumiendo datos mediante `fetch()`.
* **Unidad 2 — Concurrencia y Tolerancia a Fallas:** Validación estricta de esquemas con **Pydantic**, manejo controlado de errores HTTP (`400 Bad Request`, `404 Not Found`) y protección contra condiciones de carrera mediante `asyncio.Lock()`.
* **Unidad 3 — Persistencia y Visualización:** Gestión de catálogo en `productos.csv`, registro transaccional diario en `ventas.csv` y dashboard interactivo con indicadores KPI y gráficas dinámicas en **Chart.js**.
* **Unidad 4 — Big Data y Operación 24/7:**
  * Generación masiva de **1,500,000** de ventas históricas simuladas con **NumPy** y **Polars** exportadas a formato columnar comprimido (`ventas.parquet`).
  * Consultas multi-núcleo con **Polars** (`pl.scan_parquet()` + `pl.scan_csv()`) mediante unión virtual en memoria (`pl.concat()`) sin duplicar datos.
  * **Corte de Caja automático** en segundo plano mediante **APScheduler** (`AsyncIOScheduler`) integrado al ciclo de vida (`lifespan`) de FastAPI.

---

## Estructura del Proyecto

```text
Proyecto4/
├── backend/
│   ├── generar_parquet.py   # Script generador de 1.5M registros en ventas.parquet
│   ├── main.py              # API REST FastAPI, analítica Polars y Corte de Caja 24/7
│   ├── productos.csv        # Inventario actual de la tienda
│   └── ventas.csv           # Registro transaccional del turno en curso
├── frontend/
│   └── index.html           # Interfaz web y dashboard analítico con Chart.js
├── .gitignore               # Exclusión de archivos temporales y ventas.parquet
└── README.md                # Documentación e instrucciones de ejecución