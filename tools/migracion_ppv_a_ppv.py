# -*- coding: utf-8 -*-

import json
import pandas as pd
import os
from datetime import datetime, timedelta
from langchain.tools import tool
from pydantic.v1 import BaseModel, Field
from typing import List
from functions.funtions import connection_db, connection_db_procedure


# memoria simple (puedes migrar luego a DB)
estado_migracion = {}


class MigrationSchema(BaseModel):
    items: List[str] = Field(description="Lista de items")
    proveedor_destino: str = Field(description="Proveedor al que se quiere migrar")


@tool("validar_datos_migracion", args_schema=MigrationSchema)
def validar_datos_migracion(
    items: List[str],
    proveedor_destino: str
) -> dict:
    """
    Valida items y proveedor destino. El proveedor ACTUAL (origen) se obtiene
    automáticamente desde RMS (item_supplier, PRIMARY_SUPP_IND='Y') por cada item.
    Genera un Excel y devuelve metadata para descarga automática.
    """

    items = [str(i).strip() for i in items]
    items_query = ", ".join([f"'{i}'" for i in items])

    # ================= CONSULTAS =================
    # Descripción de los items
    sql_items = f"SELECT ITEM, SHORT_DESC FROM item_master WHERE ITEM IN ({items_query})"
    df_res_items = connection_db("rms-qa", sql_items)

    # Proveedor primario ACTUAL de cada item (origen) — se obtiene de RMS
    sql_prov_origen = f"""
        SELECT ITEM, SUPPLIER
        FROM item_supplier
        WHERE ITEM IN ({items_query})
        AND PRIMARY_SUPP_IND = 'Y'
    """
    df_prov_origen = connection_db("rms-qa", sql_prov_origen)
    # mapa item -> proveedor origen
    origen_por_item = {str(r[0]): str(r[1]) for r in df_prov_origen}

    # Conjunto de proveedores origen distintos + el destino, para traer sus nombres
    proveedores_origen = sorted(set(origen_por_item.values()))
    proveedores_para_nombre = set(proveedores_origen) | {str(proveedor_destino)}
    sups_query = ", ".join([f"'{p}'" for p in proveedores_para_nombre]) or "''"

    sql_sups = f"""
        SELECT SUPPLIER, SUP_NAME
        FROM sups
        WHERE SUPPLIER IN ({sups_query})
    """
    df_res_sups = connection_db("rms-qa", sql_sups)
    sups_detalle = {str(r[0]): r[1] for r in df_res_sups}

    # ================= EXCEL =================
    df_excel = pd.DataFrame(df_res_items, columns=['ITEM', 'DESCRIPCION'])
    # Cada item lleva su propio proveedor origen real
    df_excel['PROV_ORIGEN'] = df_excel['ITEM'].apply(
        lambda it: (
            f"{origen_por_item.get(str(it), 'N/A')} - "
            f"{sups_detalle.get(origen_por_item.get(str(it), ''), 'N/A')}"
        )
    )
    df_excel['PROV_DESTINO'] = f"{proveedor_destino} - {sups_detalle.get(str(proveedor_destino), 'N/A')}"

    nombre_archivo = f"validacion_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    ruta_fisica = f"./templates_excel/{nombre_archivo}"

    os.makedirs(os.path.dirname(ruta_fisica), exist_ok=True)
    df_excel.to_excel(ruta_fisica, index=False)

    # ================= VALIDACION =================
    items_detalle = [
        {
            "item": str(r[0]),
            "desc": r[1],
            "proveedor_origen": origen_por_item.get(str(r[0]))  # origen por item
        }
        for r in df_res_items
    ]
    encontrados = [i["item"] for i in items_detalle]
    no_encontrados = list(set(items) - set(encontrados))

    # items que no tienen proveedor primario en RMS
    sin_proveedor_origen = [i["item"] for i in items_detalle if not i["proveedor_origen"]]

    valido = (
        len(no_encontrados) == 0
        and len(sin_proveedor_origen) == 0
        and str(proveedor_destino) in sups_detalle
    )

    estado_migracion["data"] = {
        "items": items_detalle,
        "proveedor_destino": {"id": str(proveedor_destino), "nombre": sups_detalle.get(str(proveedor_destino))},
        "valido": valido
    }

    # Texto de proveedores origen detectados (para mostrar al usuario)
    if proveedores_origen:
        origen_txt = ", ".join(
            f"{p} - {sups_detalle.get(p, 'N/A')}" for p in proveedores_origen
        )
    else:
        origen_txt = "No se encontró proveedor primario en RMS"

    msg = f"""
Resumen de Validación
Items encontrados: {len(encontrados)}
Proveedor(es) Actual(es) detectado(s) en RMS: {origen_txt}
Proveedor Nuevo: {proveedor_destino}

¿Los datos en el excel son correctos? Por favor confirma con un Si o ok para proceder con la migración.
!RECUERDA! Se liberará tolerancia y se forzará el cierre del periodo.
"""

    return {
        "mensaje": msg,
        "download_file": nombre_archivo
    }


@tool("confirmar_migracion")
def confirmar_migracion() -> str:
    """
    Ejecuta la migración de items previamente validada.
    Solo debe usarse cuando el usuario confirme.
    """

    data = estado_migracion.get("data")

    if not data:
        return "No hay migración pendiente"

    if not data["valido"]:
        return "Los datos no son válidos"

    items_detalle = data["items"]

    # Agrupar items por su proveedor origen (cada item puede tener uno distinto)
    items_por_origen = {}
    for it in items_detalle:
        origen = it["proveedor_origen"]
        items_por_origen.setdefault(origen, []).append(it["item"])

    mensajes_tolerancia = []
    mensajes_periodo = []

    # =========================
    # Por cada proveedor origen: liberar tolerancia y cerrar periodo
    # =========================
    for proveedor_origen, items_origen in items_por_origen.items():
        items_str = ",".join(str(i) for i in items_origen)

        # 1 - Actualizar tolerancia
        sql_tolerancia = f"""
        update ATOM.itm_item_supplier_ppv_attr
        set TOLERANCE_PERC = 100
        where ITEM_ID in ({items_str})
        and SUPPLIER_ID = '{proveedor_origen}'
        """
        print(sql_tolerancia)
        try:
            _, rows_tolerancia = connection_db('app-support-atomqa-qa', sql_tolerancia)
            if rows_tolerancia > 0:
                print(f'✅ Tolerancia liberada (prov {proveedor_origen}, {rows_tolerancia} filas)')
                mensajes_tolerancia.append(
                    f"✅ Tolerancia liberada para proveedor {proveedor_origen} ({rows_tolerancia} filas)"
                )
            else:
                print(f'⚠️ Tolerancia prov {proveedor_origen}: sin filas para actualizar.')
                mensajes_tolerancia.append(
                    f"⚠️ Tolerancia proveedor {proveedor_origen}: sin filas para actualizar"
                )
        except Exception as e:
            print(f'❌ Error al liberar tolerancia (prov {proveedor_origen}): {e}')
            mensajes_tolerancia.append(
                f"❌ Error al liberar tolerancia proveedor {proveedor_origen}: {e}"
            )

        # 2 - Cerrar periodo proveedor
        sql_periodo = f"""
            update ATOM.sup_supplier_period
            set FORCE_END_PERIOD_IND = 'Y'
            where SUPPLIER_ID = '{proveedor_origen}'
            and TRUNC(SYSDATE) BETWEEN PERIOD_START_DATE AND PERIOD_END_DATE
        """
        print(sql_periodo)
        try:
            _, rows_periodo = connection_db('app-support-atomqa-qa', sql_periodo)
            if rows_periodo > 0:
                print(f'✅ Periodo cerrado (prov {proveedor_origen}, {rows_periodo} filas)')
                mensajes_periodo.append(
                    f"✅ Periodo cerrado para proveedor {proveedor_origen} ({rows_periodo} filas)"
                )
            else:
                print(f'⚠️ Periodo prov {proveedor_origen}: sin periodo activo.')
                mensajes_periodo.append(
                    f"⚠️ Periodo proveedor {proveedor_origen}: sin periodo activo para cerrar"
                )
        except Exception as e:
            print(f'❌ Error al cerrar periodo (prov {proveedor_origen}): {e}')
            mensajes_periodo.append(
                f"❌ Error al cerrar periodo proveedor {proveedor_origen}: {e}"
            )

    # =========================
    # Payload del procedimiento: cada item con su origen real
    # =========================
    payload = json.dumps({
        "items": [
            {"item": it["item"], "origen": it["proveedor_origen"]}
            for it in items_detalle
        ],
        "destino": data["proveedor_destino"]["id"]
    })

    now = datetime.now()
    tomorrow = now + timedelta(days=1)
    scheduled_time = tomorrow.replace(hour=5, minute=0, second=0, microsecond=0)

    print(payload)

    try:
        res = connection_db_procedure(
            "bdos-utility-qa",
            "UTILITY.SP_INSERT_PYTHON_CONTROL",
            "migracion_ppv_a_ppv.py",
            payload,
            scheduled_time
        )
        msg_procedimiento = f" Procedimiento ejecutado correctamente.\nRespuesta sistema: {res}"
    except Exception as e:
        msg_procedimiento = f"Error al ejecutar procedimiento: {e}"

    estado_migracion.clear()

    return (
        f"Migración se ejecutará mañana, te llegará un correo con el inventario antes y después de la migración.\n\n"
        f"{chr(10).join(mensajes_tolerancia)}\n"
        f"{chr(10).join(mensajes_periodo)}\n"
        f"{msg_procedimiento}"
    )