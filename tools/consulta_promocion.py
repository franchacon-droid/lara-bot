# -*- coding: utf-8 -*-
import os
import json
import socket
import cx_Oracle
import openpyxl
import pandas as pd
from langchain.tools import tool
from configparser import ConfigParser
from functions.funtions import connection_db, connection_db_procedure, crear_en_excel, create_sql, send_email, connection_db_data, connection_db_procedure_data


# Mapeo de zonas -> tiendas representativas
ZONAS = {
    "tierra firme": ["2160"],
    "tierrafirme":  ["2160"],
    "puerto libre": ["2480"],
    "puertolibre":  ["2480"],
}


def _consultar_promo_en_tienda(item, tienda):
    """
    Consulta las promociones activas de un item en una tienda especifica.
    Retorna una tupla (ok, mensaje):
      - ok=True  -> mensaje con el detalle de promociones (o aviso de "sin promociones")
      - ok=False -> mensaje de error (red/host/db)
    """
    # --- Construccion del host y verificacion DNS ---
    host_store = f'st{tienda}ve01qa'
    port_store = 1521
    sid_store = 'xstoredb'
    username_store = 'dtv'
    password_store = 'dtv'

    try:
        socket.gethostbyname(host_store)
    except socket.gaierror:
        return (
            False,
            f"Error de red: No se puede resolver el host '{host_store}'. "
            f"Verifica que la tienda '{tienda}' sea correcta y que tengas acceso a la red/VPN."
        )

    conn_store = f"{username_store}/{password_store}@{host_store}:{port_store}/{sid_store}"

    # --- Query ---
    query_promo_data = f"""
        SELECT
            II.VALUE1        AS ITEM,
            GG.TRANSLATION,
            PP.DESCRIPTION   AS DESCRIPCION,
            MAX(FF.ACTION_ARG) || '%' AS Porcentaje,
            PP.EFFECTIVE_DATE AS FECHA_EFECTIVA,
            PP.START_TIME    AS FECHA_INICIO,
            PP.END_TIME      AS FECHA_FIN,
            PP.DEAL_ID
        FROM PRC_DEAL PP
        JOIN prc_deal_field_test II  ON (PP.DEAL_ID = II.DEAL_ID)
        JOIN itm_item_cross_reference EE ON (II.VALUE1 = EE.ITEM_ID)
        JOIN prc_deal_item FF         ON (PP.DEAL_ID = FF.DEAL_ID)
        JOIN COM_TRANSLATIONS GG      ON (GG.TRANSLATION_KEY = '+ITEM:' || II.VALUE1 || ':DESCRIPTION')
        WHERE 1 = 1
          AND SYSDATE BETWEEN PP.START_TIME AND PP.END_TIME
          AND II.VALUE1 IN ({item})
        GROUP BY II.VALUE1, GG.TRANSLATION, PP.DESCRIPTION, PP.EFFECTIVE_DATE, PP.START_TIME, PP.END_TIME, PP.DEAL_ID
        ORDER BY FECHA_EFECTIVA DESC
    """

    try:
        resultados_promo = connection_db_data(conn_store, host_store, port_store, query_promo_data)
    except Exception as e:
        return (False, f"Error al consultar la tienda {tienda}: {str(e)}")

    if not resultados_promo:
        return (True, f"No se encontraron promociones activas para el ITEM: {item} en la tienda {tienda}.")

    mensaje = f"Se encontraron {len(resultados_promo)} promociones activas para el ITEM: {item} en la tienda {tienda}\n\n"

    for i, row in enumerate(resultados_promo):
        try:
            descripcion    = str(row[2]) if row[2] else 'N/A'
            porcentaje     = str(row[3]) if row[3] else 'N/A'
            fecha_efectiva = str(row[4]).split(' ')[0] if row[4] else 'N/A'
            fecha_inicio   = str(row[5]).split(' ')[0] if row[5] else 'N/A'
            fecha_fin      = str(row[6]).split(' ')[0] if row[6] else 'N/A'
            deal_id        = str(row[7]) if row[7] else 'N/A'
        except Exception:
            descripcion, porcentaje, fecha_efectiva, fecha_inicio, fecha_fin, deal_id = (
                'N/A', 'N/A', 'N/A', 'N/A', 'N/A', 'N/A'
            )

        mensaje += f"--- Promocion {i+1} ---\n"
        mensaje += f"Descripcion:    {descripcion}\n"
        mensaje += f"Porcentaje:     {porcentaje}\n"
        mensaje += f"Fecha Efectiva: {fecha_efectiva}\n"
        mensaje += f"Fecha Inicio:   {fecha_inicio}\n"
        mensaje += f"Fecha Fin:      {fecha_fin}\n"
        mensaje += f"Deal ID:        {deal_id}\n"
        mensaje += "-----------------------------\n\n"

    return (True, mensaje)


@tool("consulta_promocion")
def consulta_promocion(datos: str) -> str:
    """
    Usa esta herramienta cuando el usuario solicite informacion de promociones activas para uno o varios ITEMs.

    Se pueden pasar VARIOS items y VARIAS tiendas/zonas.

    Hay DOS formas de indicar el lugar de consulta:

    1) Por TIENDA especifica (debes incluir item Y tienda):
        "item=111961059,tienda=2160"
        Varios items y/o tiendas (separados por ; o |):
        "item=111961059;111011208,tienda=2160;2100"

    2) Por ZONA (debes incluir item Y zona). Las zonas validas son:
        - "tierra firme"  -> consulta la tienda 2160
        - "puerto libre"  -> consulta la tienda 2480
        - "ambas"         -> consulta ambas zonas (2160 y 2480)
       Ejemplos:
        "item=111961059,zona=tierra firme"
        "item=111961059,zona=puerto libre"
        "item=111961059,zona=ambas"

    REGLAS OBLIGATORIAS:
    - SIEMPRE debes incluir el item (uno o varios).
    - Debes incluir 'tienda' O 'zona' (al menos uno).
    - Si el usuario SOLO proporciono el item (sin tienda ni zona), la herramienta
      devuelve las opciones disponibles para que el usuario elija.

    Ejemplos validos:
        "item=111011208,tienda=2100"
        "item=111961059,zona=tierra firme"
        "item=111961059,zona=puerto libre"
        "item=111961059,zona=ambas"
        "item=111961059;111011208,tienda=2160;2480"

    Ejemplos que devuelven opciones (solo item):
        "item=111011208"
        "item=111961059;111011208"
    """
    items = []
    tiendas = []
    zona = None

    def _split_multi(valor):
        # Permite separar por ; o | (y también por espacios sobrantes)
        valor = valor.replace('|', ';')
        return [v.strip() for v in valor.split(';') if v.strip()]

    try:
        # --- 1. Extraccion de item(s), tienda(s) y zona ---
        partes = datos.split(',')
        for parte in partes:
            parte = parte.strip()
            if parte.lower().startswith('item='):
                items = _split_multi(parte.split('=', 1)[-1])
            elif parte.lower().startswith('tienda='):
                tiendas = _split_multi(parte.split('=', 1)[-1])
            elif parte.lower().startswith('zona='):
                zona = parte.split('=', 1)[-1].strip().lower()

        # --- 2. Validaciones ---
        if not items:
            return ("Error: El codigo de ITEM es obligatorio. "
                    "Formato esperado: 'item=111961059,tienda=2160' o 'item=111961059,zona=tierra firme'")

        # --- 2.1 Si SOLO se paso el item -> mostrar opciones ---
        if not tiendas and not zona:
            items_txt = ", ".join(items)
            return (
                f"Indicaste el/los ITEM(s): {items_txt}, pero falta el lugar de consulta. "
                f"Por favor elige una de las siguientes opciones:\n\n"
                f"1) Zona PUERTO LIBRE  -> se consulta en la tienda 2480\n"
                f"2) Zona TIERRA FIRME  -> se consulta en la tienda 2160\n"
                f"3) AMBAS zonas        -> se consulta en ambas (2480 y 2160)\n"
                f"4) Una TIENDA especifica -> ingresa el codigo de la tienda\n\n"
                f"Ejemplos:\n"
                f"   'item={items_txt},zona=puerto libre'\n"
                f"   'item={items_txt},zona=tierra firme'\n"
                f"   'item={items_txt},zona=ambas'\n"
                f"   'item={items_txt},tienda=2100'"
            )

        # --- 3. Determinar tiendas a consultar ---
        # consultas = lista de tuplas (etiqueta_zona_o_None, tienda)
        consultas = []

        if zona:
            if zona in ("ambas", "ambas zonas", "todas"):
                consultas.append(("PUERTO LIBRE", "2480"))
                consultas.append(("TIERRA FIRME", "2160"))
            else:
                tiendas_zona = ZONAS.get(zona)
                if not tiendas_zona:
                    return ("Error: La zona '{}' no es valida. Zonas validas: "
                            "tierra firme, puerto libre, ambas.".format(zona))
                for t in tiendas_zona:
                    consultas.append((zona.upper(), t))

        if tiendas:
            for t in tiendas:
                consultas.append((None, t))

        # --- 4. Consultar cada combinacion item x tienda ---
        bloques = []
        for etiqueta_zona, t in consultas:
            for it in items:
                ok, msg = _consultar_promo_en_tienda(it, t)

                if etiqueta_zona:
                    encabezado = f"===== ZONA: {etiqueta_zona} | TIENDA: {t} | ITEM: {it} =====\n"
                else:
                    encabezado = f"===== TIENDA: {t} | ITEM: {it} =====\n"

                bloques.append(encabezado + msg)

        return "\n".join(bloques)

    except Exception as e:
        ref = ";".join(tiendas) if tiendas else (zona if zona else "N/A")
        items_txt = ";".join(items) if items else "N/A"
        return f"Error al consultar las promociones para el/los ITEM(s) {items_txt} ({ref}): {str(e)}"