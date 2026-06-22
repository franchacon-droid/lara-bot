# -*- coding: utf-8 -*-
# tools/consulta_precio.py
import cx_Oracle
from langchain.tools import tool
from functions.funtions import connection_db, connection_db_procedure, connection_db_data, crear_en_excel, create_sql, send_email


# Mapeo de zonas -> tiendas representativas
ZONAS = {
    "tierra firme": ["2160"],
    "tierrafirme":  ["2160"],
    "puerto libre": ["2480"],
    "puertolibre":  ["2480"],
}


def _consultar_precio_en_tienda(item, tienda):
    """
    Consulta los precios (RMS, FTS, Tienda, Promocion) de un item en una tienda especifica.
    'tienda' puede ser None para consultar solo RMS y FTS sin ubicacion especifica.
    Retorna el mensaje formateado con el detalle de precios.
    """
    tienda_existente = tienda if tienda else None

    print("[INFO] Consultando item=" + str(item) + ", tienda=" + str(tienda_existente))

    # --- Precio RMS ---
    query_rms = "SELECT UNIT_RETAIL FROM item_loc WHERE item='" + item + "' AND loc='" + str(tienda_existente) + "'"
    consulta_rms = connection_db("rms-qa", query_rms)
    if consulta_rms and consulta_rms[0] and consulta_rms[0][0] is not None:
        precio_rms = consulta_rms[0][0]
    else:
        precio_rms = "No disponible"

    # --- Precio FTS ---
    query_fts = (
        "SELECT SELLING_UNIT_RETAIL FROM FTRETAIL.REGULAR_PRICE_CHANGE "
        "WHERE ITEM IN ('" + item + "') AND LOCATION = '" + str(tienda_existente) + "' "
        "AND EFFECTIVE_DATE = ("
        "  SELECT MAX(EFFECTIVE_DATE) FROM FTRETAIL.REGULAR_PRICE_CHANGE "
        "  WHERE LOCATION IN ('" + str(tienda_existente) + "') AND ITEM IN ('" + item + "') "
        "  AND EFFECTIVE_DATE <= SYSDATE"
        ")"
    )
    consulta_fts = connection_db("fts-ftretail-qa", query_fts)
    if consulta_fts and consulta_fts[0] and consulta_fts[0][0] is not None:
        precio_fts = consulta_fts[0][0]
    else:
        precio_fts = "No disponible"

    # --- Precio Promocion y Tienda (solo si se proporciono tienda) ---
    precio_tienda = "N/A"
    precio_promocion = "N/A"

    if tienda_existente:
        # Precio de Promocion
        query_promo = (
            "SELECT ORIGINAL_RETAIL FROM ODI_FTS.ODI_PROMOS_ETIQUETADO "
            "WHERE ITEM='" + item + "' AND LOCATION = " + str(tienda_existente)
        )
        consulta_promo = connection_db("fts-odi-qa", query_promo)
        if consulta_promo and consulta_promo[0] and consulta_promo[0][0] is not None:
            precio_promocion = consulta_promo[0][0]
        else:
            precio_promocion = "No disponible"

        # Precio de Tienda
        host_store = "st" + str(tienda_existente) + "ve01qa"
        port_store = 1521
        sid_store = "xstoredb"
        username_store = "dtv"
        password_store = "dtv"
        conn_store = username_store + "/" + password_store + "@" + host_store + ":" + str(port_store) + "/" + sid_store

        query_tienda = f"SELECT PRICE FROM itm_item_prices WHERE item_id IN ('{item}') AND EFFECTIVE_DATE = (SELECT MAX(EFFECTIVE_DATE) FROM itm_item_prices WHERE item_id IN ('{item}') AND EFFECTIVE_DATE <= SYSDATE)"
        try:
            print(query_tienda)
            consulta_tienda = connection_db_data(conn_store, host_store, port_store, query_tienda)
            if consulta_tienda and consulta_tienda[0] and consulta_tienda[0][0] is not None:
                precio_tienda = consulta_tienda[0][0]
            else:
                precio_tienda = "No disponible"
        except Exception as e_tienda:
            print("[WARN] No se pudo obtener precio de tienda: " + str(e_tienda))
            precio_tienda = "No disponible"

    # --- Nombre / descripcion del item ---
    query_nombre_item = "SELECT ITEM_DESC FROM item_master WHERE ITEM_PARENT IN ('" + item + "')"
    consulta_nombre = connection_db("rms-qa", query_nombre_item)
    if consulta_nombre and consulta_nombre[0] and consulta_nombre[0][0]:
        descripcion_item = consulta_nombre[0][0]
    else:
        descripcion_item = "Descripcion no disponible"

    print("[INFO] Descripcion item: " + str(descripcion_item))

    # --- Construccion del mensaje de respuesta ---
    tienda_label = tienda_existente if tienda_existente else "N/A"
    mensaje = (
        "A continuacion te comparto el precio del " + item + " - " + descripcion_item + "\n\n"
        "--- Detalles de Precio ---\n"
        "-Precio en RMS = " + str(precio_rms) + "\n"
        "-Precio en FTS = " + str(precio_fts) + "\n"
        "-Precio en Tienda (" + tienda_label + ") = " + str(precio_tienda) + "\n"
        "-Precio de Promocion = " + str(precio_promocion) + "\n"
    )
    return mensaje


@tool("consulta_precio")
def consulta_precio(datos: str) -> str:
    """
    Usa esta herramienta cuando el usuario te solicite informacion de precio de uno o varios ITEMs.
    Siempre le vas a dar el precio de RMS y FTS, y si se indica una tienda, ademas le envias
    el precio de la tienda y de promocion.

    Se pueden pasar VARIOS items y VARIAS tiendas/zonas.

    Hay DOS formas de indicar el lugar de consulta:

    1) Por TIENDA especifica (debes incluir item Y tienda):
        "item=111108956,tienda=2210"
        Varios items y/o tiendas (separados por ; o |):
        "item=111108956;111961059,tienda=2210;2480"

    2) Por ZONA (debes incluir item Y zona). Las zonas validas son:
        - "tierra firme"  -> consulta la tienda 2160
        - "puerto libre"  -> consulta la tienda 2480
        - "ambas"         -> consulta ambas zonas (2160 y 2480)
       Ejemplos:
        "item=111108956,zona=tierra firme"
        "item=111108956,zona=puerto libre"
        "item=111108956,zona=ambas"

    REGLAS OBLIGATORIAS:
    - SIEMPRE debes incluir el item (uno o varios).
    - Debes incluir 'tienda' O 'zona' (al menos uno).
    - Si el usuario SOLO proporciono el item (sin tienda ni zona), la herramienta
      devuelve las opciones disponibles para que el usuario elija.

    Ejemplos validos:
        "item=111108956,tienda=2210"
        "item=111108956,zona=tierra firme"
        "item=111108956,zona=puerto libre"
        "item=111108956,zona=ambas"
        "item=111108956;111961059,tienda=2160;2480"

    Ejemplos que devuelven opciones (solo item):
        "item=111108956"
        "item=111108956;111961059"
    """
    items = []
    tiendas = []
    zona = None

    def _split_multi(valor):
        # Permite separar por ; o | (y limpia espacios sobrantes)
        valor = valor.replace('|', ';')
        return [v.strip() for v in valor.split(';') if v.strip()]

    try:
        # --- 1. Extraccion de item(s), tienda(s) y zona ---
        partes = datos.split(",")
        for parte in partes:
            parte = parte.strip()
            if parte.lower().startswith("item="):
                items = _split_multi(parte.split("=", 1)[-1])
            elif parte.lower().startswith("tienda="):
                tiendas = _split_multi(parte.split("=", 1)[-1])
            elif parte.lower().startswith("zona="):
                zona = parte.split("=", 1)[-1].strip().lower()

        # --- 2. Validaciones ---
        if not items:
            return ("Error: El codigo de ITEM es obligatorio. "
                    "Formato esperado: 'item=111108956,tienda=2210' o 'item=111108956,zona=tierra firme'")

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
                f"   'item={items_txt},tienda=2210'"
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
                try:
                    msg = _consultar_precio_en_tienda(it, t)
                except Exception as e_item:
                    msg = ("Error al consultar el ITEM " + str(it) +
                           " en la tienda " + str(t) + ": " + str(e_item) + "\n")

                if etiqueta_zona:
                    encabezado = f"===== ZONA: {etiqueta_zona} | TIENDA: {t} =====\n"
                else:
                    encabezado = f"===== TIENDA: {t} =====\n"

                bloques.append(encabezado + msg)

        return "\n".join(bloques)

    except Exception as e:
        ref = ";".join(tiendas) if tiendas else (zona if zona else "N/A")
        items_txt = ";".join(items) if items else "N/A"
        return "Error al consultar los precios para el/los ITEM(s) " + items_txt + " (" + ref + "): " + str(e)