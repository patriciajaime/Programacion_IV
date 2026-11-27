"""
==============================================================================
Asignatura:   Programación IV
Profesor:     Diego Alberto Ayala Vázquez
Autora:       Patricia Jaime
Fecha:        Noviembre de 2026
==============================================================================

Backend de la Tiendita 24/7: Big Data con Polars, Parquet y Corte de Caja (Proyecto 4).

Integra las 4 unidades de Programación IV:
- Unidad 1: API REST asíncrona con FastAPI.
- Unidad 2: Validaciones Pydantic, manejo de excepciones HTTP y control de concurrencia (asyncio.Lock).
- Unidad 3: Persistencia transaccional en CSV (productos.csv y ventas.csv).
- Unidad 4: Analítica multi-núcleo con Polars sobre Parquet + CSV y Corte de Caja automático con APScheduler.

==============================================================================

"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
import os
from typing import Any, Dict, List

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
import polars as pl
from pydantic import BaseModel, Field

# ==============================================================================
# RUTAS DE ARCHIVOS Y CONTROL DE CONCURRENCIA (UNIDAD 2 Y 3)
# ==============================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRODUCTOS_CSV = os.path.join(BASE_DIR, "productos.csv")
VENTAS_CSV = os.path.join(BASE_DIR, "ventas.csv")
VENTAS_PARQUET = os.path.join(BASE_DIR, "ventas.parquet")

# Esquema oficial obligatorio de 6 columnas (idéntico en CSV y Parquet)
ESQUEMA_VENTAS = {
    "id_venta": pl.Int64,
    "fecha": pl.Utf8,
    "producto": pl.Utf8,
    "precio": pl.Float64,
    "cantidad": pl.Int64,
    "monto_total": pl.Float64,
}

# Candado asíncrono (asyncio.Lock) para evitar condiciones de carrera
# (race conditions) cuando dos clientes compran al mismo tiempo o cuando corre el Corte de Caja.
lock = asyncio.Lock()


# ==============================================================================
# TAREA PROGRAMADA: CORTE DE CAJA AUTOMÁTICO 24/7 (UNIDAD 4)
# ==============================================================================

async def ejecutar_corte_de_caja() -> None:
    """
    Proceso automático en segundo plano que:
    1. Lee las ventas recientes acumuladas en ventas.csv (si existen).
    2. Las fusiona físicamente con el histórico en ventas.parquet.
    3. Vacía ventas.csv dejando únicamente los encabezados para el siguiente turno.
    Todo bajo 'async with lock:' para no interferir con compras en tiempo real.
    """
    async with lock:
        if not os.path.exists(VENTAS_CSV):
            return

        # Leer las ventas acumuladas del turno actual
        df_csv = pl.read_csv(VENTAS_CSV, schema=ESQUEMA_VENTAS)

        # Si no hay ventas nuevas en el turno, no hace falta reescribir Parquet
        if df_csv.is_empty():
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Corte de Caja: Sin ventas nuevas que archivar.")
            return

        # Fusionar ventas.parquet existente con las ventas nuevas de ventas.csv
        if os.path.exists(VENTAS_PARQUET):
            df_parquet = pl.read_parquet(VENTAS_PARQUET)
            df_combinado = pl.concat([df_parquet, df_csv])
        else:
            df_combinado = df_csv

        # Guardar el archivo Parquet actualizado en disco
        df_combinado.write_parquet(VENTAS_PARQUET, compression="snappy")

        # Vaciar ventas.csv dejando únicamente la fila de encabezados
        df_vacio = pl.DataFrame(schema=ESQUEMA_VENTAS)
        df_vacio.write_csv(VENTAS_CSV)

        print(
            f"[{datetime.now().strftime('%H:%M:%S')}] Corte de Caja EXITOSO: "
            f"{df_csv.height} venta(s) archivada(s) en ventas.parquet. Total histórico: {df_combinado.height:,}."
        )


# Ciclo de vida (lifespan) de FastAPI para arrancar y detener APScheduler
@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = AsyncIOScheduler()
    # Programado cada 2 minutos para demostración en clase (en producción sería trigger="cron", hour=23, minute=59)
    scheduler.add_job(ejecutar_corte_de_caja, "interval", minutes=2, id="corte_caja_automatico")
    scheduler.start()
    print(">>> APScheduler iniciado: Corte de Caja automático activo cada 2 minutos.")
    yield
    scheduler.shutdown()
    print(">>> APScheduler detenido correctamente.")


# Declaración de la variable principal 'app' de FastAPI
app = FastAPI(
    title="API Tiendita 24/7 — Cumbre & Bosque",
    description="Big Data con Polars, Parquet y Corte de Caja automático con APScheduler.",
    version="2.0.0",
    lifespan=lifespan,
)

# Configuración de CORS para comunicación con el frontend HTML/JS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==============================================================================
# MODELOS PYDANTIC (UNIDAD 2)
# ==============================================================================

class ProductoNuevo(BaseModel):
    """Valida los tipos y rangos al dar de alta un artículo en el catálogo."""
    nombre: str = Field(..., min_length=2, max_length=100)
    precio: float = Field(..., gt=0)
    stock: int = Field(..., ge=0)


class CompraRequest(BaseModel):
    """Valida que la cantidad comprada sea un entero positivo."""
    cantidad: int = Field(default=1, gt=0)


# ==============================================================================
# FUNCIONES AUXILIARES DE LECTURA Y ESCRITURA
# ==============================================================================

def leer_productos() -> pl.DataFrame:
    """Lee el inventario actual desde productos.csv usando Polars."""
    esquema_prod = {"id": pl.Int64, "nombre": pl.Utf8, "precio": pl.Float64, "stock": pl.Int64}
    if not os.path.exists(PRODUCTOS_CSV):
        return pl.DataFrame(schema=esquema_prod)
    return pl.read_csv(PRODUCTOS_CSV, schema=esquema_prod)


def obtener_lazyframe_ventas_totales() -> pl.LazyFrame:
    """
    Unión virtual (Lazy Evaluation) con Polars.
    Combina en memoria RAM el histórico masivo (ventas.parquet) con las compras
    del turno actual (ventas.csv) mediante pl.concat(), sin duplicar datos ni
    reescribir el archivo Parquet en cada consulta.
    """
    fuentes: List[pl.LazyFrame] = []

    if os.path.exists(VENTAS_PARQUET):
        fuentes.append(pl.scan_parquet(VENTAS_PARQUET))

    if os.path.exists(VENTAS_CSV):
        fuentes.append(pl.scan_csv(VENTAS_CSV, schema=ESQUEMA_VENTAS))

    if not fuentes:
        return pl.DataFrame(schema=ESQUEMA_VENTAS).lazy()

    return pl.concat(fuentes)


def calcular_siguiente_id_venta() -> int:
    """Obtiene el siguiente id_venta consecutivo considerando tanto Parquet como CSV."""
    lf_ventas = obtener_lazyframe_ventas_totales()
    resultado = lf_ventas.select(pl.col("id_venta").max()).collect()
    max_id = resultado.item()
    return int(max_id + 1) if max_id is not None else 1


# ==============================================================================
# ENDPOINTS CRUD DE INVENTARIO Y VENTAS (UNIDADES 1, 2 Y 3)
# ==============================================================================

# Endpoint GET para consultar el inventario
@app.get("/productos", response_model=List[Dict[str, Any]], tags=["Inventario"])
def obtener_productos() -> List[Dict[str, Any]]:
    df_productos = leer_productos()
    return df_productos.to_dicts()


# Endpoint POST para crear un producto nuevo en productos.csv
@app.post("/productos", status_code=status.HTTP_201_CREATED, tags=["Inventario"])
async def crear_producto(producto: ProductoNuevo) -> Dict[str, Any]:
    async with lock:
        df_productos = leer_productos()
        nuevo_id = int(df_productos["id"].max() + 1) if not df_productos.is_empty() else 1

        nuevo_registro = pl.DataFrame({
            "id": [nuevo_id],
            "nombre": [producto.nombre.strip()],
            "precio": [round(producto.precio, 2)],
            "stock": [producto.stock],
        }, schema={"id": pl.Int64, "nombre": pl.Utf8, "precio": pl.Float64, "stock": pl.Int64})

        df_actualizado = pl.concat([df_productos, nuevo_registro])
        df_actualizado.write_csv(PRODUCTOS_CSV)

        return {
            "mensaje": "Producto registrado exitosamente en el catálogo.",
            "producto": nuevo_registro.to_dicts()[0],
        }


# Endpoint asíncrono de compra protegido con Lock
@app.post("/productos/{producto_id}", tags=["Ventas"])
async def comprar_producto(producto_id: int, compra: CompraRequest) -> Dict[str, Any]:
    """
    Procesa una venta en tiempo real:
    - Usa 'async with lock:' para evitar sobreventa si dos clientes compran simultáneamente.
    - Lanza HTTPException 404 si el ID no existe y 400 si el stock es 0 o insuficiente.
    - Escribe la nueva fila únicamente en ventas.csv (rápido y ligero) sin tocar ventas.parquet.
    """
    async with lock:
        df_productos = leer_productos()

        # Filtrar el producto solicitado
        df_encontrado = df_productos.filter(pl.col("id") == producto_id)
        if df_encontrado.is_empty():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No se encontró ningún producto con el ID {producto_id}.",
            )

        fila_prod = df_encontrado.to_dicts()[0]
        stock_disponible = int(fila_prod["stock"])

        # Si el stock es 0 o menor a la cantidad pedida, rechaza con error 400
        if stock_disponible < compra.cantidad:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Stock insuficiente. Solo quedan {stock_disponible} unidades disponibles.",
            )

        # 1. Descontar stock en productos.csv
        df_productos_actualizado = df_productos.with_columns(
            pl.when(pl.col("id") == producto_id)
            .then(pl.col("stock") - compra.cantidad)
            .otherwise(pl.col("stock"))
            .alias("stock")
        )
        df_productos_actualizado.write_csv(PRODUCTOS_CSV)

        # 2. Registrar la nueva venta únicamente en ventas.csv
        nuevo_id_venta = calcular_siguiente_id_venta()
        nombre_producto = str(fila_prod["nombre"])
        precio_unitario = float(fila_prod["precio"])
        monto_total = round(precio_unitario * compra.cantidad, 2)
        fecha_hoy = datetime.now().strftime("%Y-%m-%d")

        df_ventas_csv = (
            pl.read_csv(VENTAS_CSV, schema=ESQUEMA_VENTAS)
            if os.path.exists(VENTAS_CSV)
            else pl.DataFrame(schema=ESQUEMA_VENTAS)
        )

        nueva_venta = pl.DataFrame({
            "id_venta": [nuevo_id_venta],
            "fecha": [fecha_hoy],
            "producto": [nombre_producto],
            "precio": [precio_unitario],
            "cantidad": [compra.cantidad],
            "monto_total": [monto_total],
        }, schema=ESQUEMA_VENTAS)

        df_ventas_csv_actualizado = pl.concat([df_ventas_csv, nueva_venta])
        df_ventas_csv_actualizado.write_csv(VENTAS_CSV)

        return {
            "mensaje": f"Compra #{nuevo_id_venta}: {compra.cantidad} unidad(es) de '{nombre_producto}'.",
            "id_venta": nuevo_id_venta,
            "monto_total": monto_total,
        }


# Endpoint DELETE para eliminar un producto del inventario
@app.delete("/productos/{producto_id}", tags=["Inventario"])
async def eliminar_producto(producto_id: int) -> Dict[str, str]:
    async with lock:
        df_productos = leer_productos()

        if df_productos.filter(pl.col("id") == producto_id).is_empty():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No se encontró el producto con ID {producto_id} para eliminar.",
            )

        df_filtrado = df_productos.filter(pl.col("id") != producto_id)
        df_filtrado.write_csv(PRODUCTOS_CSV)

        return {"mensaje": f"Producto con ID {producto_id} eliminado correctamente."}


# ==============================================================================
# ENDPOINTS ANALÍTICOS MULTI-NÚCLEO CON POLARS (UNIDAD 4)
# ==============================================================================

@app.get("/api/kpis", tags=["Analítica"])
@app.get("/api/analisis/kpis", tags=["Analítica"])
def obtener_kpis() -> Dict[str, Any]:
    """
    Calcula en paralelo con Polars los KPIs uniendo ventas.parquet + ventas.csv.
    Soporta tanto /api/kpis (frontend) como /api/analisis/kpis (especificación oficial).
    """
    lf_ventas = obtener_lazyframe_ventas_totales()

    resumen = lf_ventas.select([
        pl.col("monto_total").sum().alias("ingresos_totales"),
        pl.len().alias("total_transacciones"),
        pl.col("monto_total").mean().alias("ticket_promedio"),
    ]).collect()

    total_tx = int(resumen["total_transacciones"][0])
    if total_tx == 0:
        return {
            "ingresos_totales": 0.0,
            "total_transacciones": 0,
            "ticket_promedio": 0.0,
            "producto_estrella": "Sin ventas aún",
        }

    # Calcular producto estrella agrupando por producto y sumando cantidades en paralelo
    top_prod = (
        lf_ventas.group_by("producto")
        .agg(pl.col("cantidad").sum().alias("total_unidades"))
        .sort("total_unidades", descending=True)
        .limit(1)
        .collect()
    )
    producto_estrella = str(top_prod["producto"][0])

    return {
        "ingresos_totales": round(float(resumen["ingresos_totales"][0]), 2),
        "total_transacciones": total_tx,
        "ticket_promedio": round(float(resumen["ticket_promedio"][0]), 2),
        "producto_estrella": producto_estrella,
    }


@app.get("/api/graficas/productos", response_model=List[Dict[str, Any]], tags=["Analítica"])
@app.get("/api/analisis/mas-vendidos", response_model=List[Dict[str, Any]], tags=["Analítica"])
def obtener_ventas_por_producto() -> List[Dict[str, Any]]:
    """
    Agrupa los millones de registros de Parquet + CSV por producto en paralelo con Polars
    y retorna una lista de diccionarios (JSON) lista para Chart.js.
    """
    lf_ventas = obtener_lazyframe_ventas_totales()

    df_agrupado = (
        lf_ventas.group_by("producto")
        .agg(
            pl.col("monto_total").sum().round(2).alias("monto_total"),
            pl.col("cantidad").sum().alias("unidades_vendidas"),
        )
        .sort("monto_total", descending=True)
        .collect()
    )
    return df_agrupado.to_dicts()


@app.get("/api/graficas/fechas", response_model=List[Dict[str, Any]], tags=["Analítica"])
def obtener_ventas_por_fecha() -> List[Dict[str, Any]]:
    """
    Agrupa los últimos 30 días de ventas para que la gráfica de líneas en Chart.js
    se visualice limpia, clara y responda al instante al registrar nuevas compras hoy.
    """
    lf_ventas = obtener_lazyframe_ventas_totales()

    df_fechas = (
        lf_ventas.group_by("fecha")
        .agg(pl.col("monto_total").sum().round(2).alias("monto_total"))
        .sort("fecha", descending=True)
        .limit(30)
        .sort("fecha")
        .collect()
    )
    return df_fechas.to_dicts()