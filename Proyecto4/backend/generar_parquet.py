"""
==============================================================================
Asignatura:   Programación IV
Profesor:     Diego Alberto Ayala Vázquez
Autora:       Patricia Jaime
Fecha:        26 de Noviembre de 2026
==============================================================================

Script independiente de generación masiva de datos históricos (Proyecto 4 - Unidad 4).
Lee los productos y precios reales de 'productos.csv', genera 1,500,000 de ventas
simuladas usando NumPy (vectorización) y las exporta a 'ventas.parquet' con Polars.

"""

from datetime import datetime, timedelta
import os
import time

import numpy as np
import polars as pl

# Rutas absolutas dentro de la carpeta backend/
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRODUCTOS_CSV = os.path.join(BASE_DIR, "productos.csv")
VENTAS_CSV = os.path.join(BASE_DIR, "ventas.csv")
VENTAS_PARQUET = os.path.join(BASE_DIR, "ventas.parquet")

# Cantidad de registros históricos a generar (entre 1,000,000 y 2,000,000)
TOTAL_REGISTROS = 1_500_000


def generar_historico_parquet() -> None:
    """
    Genera millones de transacciones simuladas respetando el esquema exacto:
    (id_venta, fecha, producto, precio, cantidad, monto_total).
    """
    inicio = time.perf_counter()

    if not os.path.exists(PRODUCTOS_CSV):
        raise FileNotFoundError(f"No se encontró el catálogo en {PRODUCTOS_CSV}")

    # 1. Leer los productos y precios reales de nuestra tienda con Polars
    df_productos = pl.read_csv(PRODUCTOS_CSV)
    nombres_productos = df_productos["nombre"].to_list()
    precios_productos = df_productos["precio"].to_numpy()

    if len(nombres_productos) == 0:
        raise ValueError("El archivo productos.csv está vacío. Agrega al menos un producto.")

    print(f"Generando {TOTAL_REGISTROS:,} registros históricos con NumPy y Polars...")

    # 2. Inicializar generador aleatorio de NumPy (semilla fija para reproducibilidad)
    rng = np.random.default_rng(seed=42)

    # Generar IDs consecutivos del 1 al 1,500,000
    ids_venta = np.arange(1, TOTAL_REGISTROS + 1, dtype=np.int64)

    # Elegir índices aleatorios de productos para las 1.5M filas en milisegundos
    indices_elegidos = rng.integers(0, len(nombres_productos), size=TOTAL_REGISTROS)

    # Asignar nombres y precios correspondientes a cada venta
    productos_simulados = np.array(nombres_productos)[indices_elegidos]
    precios_simulados = np.round(precios_productos[indices_elegidos].astype(np.float64), 2)

    # Cantidades compradas por transacción (entre 1 y 5 unidades)
    cantidades_simuladas = rng.integers(1, 6, size=TOTAL_REGISTROS, dtype=np.int64)

    # Cálculo vectorizado del monto total (precio * cantidad)
    montos_totales = np.round(precios_simulados * cantidades_simuladas, 2)

    # 3. Generar fechas distribuidas en los últimos 365 días (formato YYYY-MM-DD)
    dias_atras = rng.integers(0, 365, size=TOTAL_REGISTROS)
    fecha_base = datetime.now().date()
    lista_fechas_str = [
        (fecha_base - timedelta(days=int(d))).strftime("%Y-%m-%d")
        for d in range(365)
    ]
    fechas_simuladas = np.array(lista_fechas_str)[dias_atras]

    # 4. Construir el DataFrame de Polars con el esquema oficial exacto (6 columnas)
    df_historico = pl.DataFrame({
        "id_venta": pl.Series(ids_venta, dtype=pl.Int64),
        "fecha": pl.Series(fechas_simuladas, dtype=pl.Utf8),
        "producto": pl.Series(productos_simulados, dtype=pl.Utf8),
        "precio": pl.Series(precios_simulados, dtype=pl.Float64),
        "cantidad": pl.Series(cantidades_simuladas, dtype=pl.Int64),
        "monto_total": pl.Series(montos_totales, dtype=pl.Float64),
    })

    # 5. Exportar a formato columnar comprimido Parquet 
    df_historico.write_parquet(VENTAS_PARQUET, compression="snappy")

    # 6. Reiniciar ventas.csv únicamente con los 6 encabezados oficiales para el turno actual
    df_plantilla_csv = pl.DataFrame(schema={
        "id_venta": pl.Int64,
        "fecha": pl.Utf8,
        "producto": pl.Utf8,
        "precio": pl.Float64,
        "cantidad": pl.Int64,
        "monto_total": pl.Float64,
    })
    df_plantilla_csv.write_csv(VENTAS_CSV)

    fin = time.perf_counter()
    tamano_mb = os.path.getsize(VENTAS_PARQUET) / (1024 * 1024)
    print(f"Listo en {fin - inicio:.2f} segundos.")
    print(f"Archivo creado: {VENTAS_PARQUET} ({tamano_mb:.2f} MB)")
    print(f"Plantilla inicializada: {VENTAS_CSV} (solo encabezados)")


if __name__ == "__main__":
    generar_historico_parquet()