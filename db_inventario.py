"""Módulo de consulta de solo lectura sobre la vista vw_stock_disponible en Supabase (PostgreSQL)."""

from __future__ import annotations

import logging
import os
from datetime import datetime
from decimal import Decimal
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor

logger = logging.getLogger("uvicorn.error")

_SECTOR_NORMALIZATION = {
    "mineria": "Minería",
    "construccion": "Construcción",
    "agricola": "Agrícola",
    "energia": "Energía",
    "marino": "Marino",
}


def _clean_filter(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _normalize_sector(sector: str | None) -> str | None:
    cleaned = _clean_filter(sector)
    if cleaned is None:
        return None
    return _SECTOR_NORMALIZATION.get(cleaned.lower(), cleaned)


def _get_database_url() -> str | None:
    raw = os.environ.get("DATABASE_URL", "").strip()
    if not raw:
        return None
    if raw.startswith("DATABASE_URL="):
        raw = raw[len("DATABASE_URL="):].strip()
    return raw or None


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    precio = row.get("precio_referencial_usd")
    if isinstance(precio, Decimal):
        precio_num = float(precio)
        precio_texto = f"USD {precio:,.2f}"
    elif precio is not None:
        precio_num = float(precio)
        precio_texto = f"USD {precio_num:,.2f}"
    else:
        precio_num = None
        precio_texto = None

    actualizacion = row.get("ultima_actualizacion")
    if isinstance(actualizacion, datetime):
        actualizacion_iso = actualizacion.isoformat()
        actualizacion_legible = actualizacion.strftime("%Y-%m-%d %H:%M:%S %Z").strip()
    else:
        actualizacion_iso = str(actualizacion) if actualizacion is not None else None
        actualizacion_legible = actualizacion_iso

    return {
        "id_inventario": row.get("id_inventario"),
        "modelo_cat": row.get("modelo_cat"),
        "tipo_equipo": row.get("tipo_equipo"),
        "sector": row.get("sector"),
        "sucursal": row.get("sucursal"),
        "ciudad": row.get("ciudad"),
        "region": row.get("region"),
        "telefono_contacto": row.get("telefono_contacto"),
        "unidades_disponibles": row.get("unidades_disponibles"),
        "hay_stock": bool(row.get("hay_stock")),
        "estado_stock": row.get("estado_stock"),
        "modalidad_comercial": row.get("modalidad_comercial"),
        "precio_referencial_usd": precio_num,
        "precio_referencial_formateado": precio_texto,
        "tiempo_entrega_dias": row.get("tiempo_entrega_dias"),
        "ultima_actualizacion": actualizacion_iso,
        "ultima_actualizacion_legible": actualizacion_legible,
    }


def consultar_inventario_ferreyros(
    modelo: str | None = None,
    ciudad: str | None = None,
    sector: str | None = None,
    modalidad: str | None = None,
) -> dict[str, Any]:
    """Ejecuta un SELECT parametrizado sobre vw_stock_disponible en Supabase."""
    db_url = _get_database_url()
    if not db_url:
        logger.error("DATABASE_URL no está configurada en el entorno del servidor.")
        return {
            "status": "error_conexion",
            "mensaje": (
                "El sistema de inventario en tiempo real no está disponible temporalmente "
                "(configuración de base de datos ausente)."
            ),
            "total_resultados": 0,
            "resultados": [],
        }

    filtros = {
        "modelo": _clean_filter(modelo),
        "ciudad": _clean_filter(ciudad),
        "sector": _normalize_sector(sector),
        "modalidad": _clean_filter(modalidad),
    }

    where_clauses: list[str] = []
    params: list[Any] = []

    if filtros["modelo"]:
        where_clauses.append("modelo_cat ILIKE %s")
        params.append(f"%{filtros['modelo']}%")
    if filtros["ciudad"]:
        where_clauses.append("ciudad ILIKE %s")
        params.append(f"%{filtros['ciudad']}%")
    if filtros["sector"]:
        where_clauses.append("sector ILIKE %s")
        params.append(f"%{filtros['sector']}%")
    if filtros["modalidad"]:
        where_clauses.append("modalidad_comercial ILIKE %s")
        params.append(f"%{filtros['modalidad']}%")

    query = (
        "SELECT id_inventario, modelo_cat, tipo_equipo, sector, sucursal, ciudad, region, "
        "telefono_contacto, unidades_disponibles, hay_stock, estado_stock, modalidad_comercial, "
        "precio_referencial_usd, tiempo_entrega_dias, ultima_actualizacion "
        "FROM vw_stock_disponible"
    )
    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)
    query += " ORDER BY modelo_cat, ciudad"

    conn = None
    cur = None
    try:
        conn = psycopg2.connect(db_url, sslmode="require", connect_timeout=8)
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(query, params)
        rows = cur.fetchall()
    except psycopg2.Error as exc:
        logger.exception("Error de PostgreSQL al consultar vw_stock_disponible: %s", exc)
        return {
            "status": "error_conexion",
            "mensaje": (
                "No se pudo conectar con la base de datos de inventario en tiempo real en este momento. "
                "Indica esta indisponibilidad temporal al usuario sin inventar stock ni precios."
            ),
            "total_resultados": 0,
            "resultados": [],
        }
    except Exception as exc:
        logger.exception("Error inesperado al consultar inventario: %s", exc)
        return {
            "status": "error_conexion",
            "mensaje": (
                "Ocurrió una falla temporal al consultar el inventario. "
                "Indica la indisponibilidad temporal al usuario sin inventar datos."
            ),
            "total_resultados": 0,
            "resultados": [],
        }
    finally:
        if cur is not None:
            try:
                cur.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    if not rows:
        return {
            "status": "sin_resultados",
            "mensaje": (
                "No se encontraron registros en vw_stock_disponible para los filtros indicados. "
                "Informa al usuario que no hay coincidencias o stock registrado para esa búsqueda sin inventar precios ni cantidades."
            ),
            "filtros_aplicados": filtros,
            "total_resultados": 0,
            "resultados": [],
        }

    resultados = [_serialize_row(dict(row)) for row in rows]
    return {
        "status": "ok",
        "filtros_aplicados": filtros,
        "total_resultados": len(resultados),
        "resultados": resultados,
    }
