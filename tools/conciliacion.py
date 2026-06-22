# -*- coding: utf-8 -*-
import os
import calendar
import pandas as pd
import openpyxl
from datetime import datetime, timedelta
from openpyxl import Workbook
from openpyxl import load_workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from langchain.tools import tool
from pydantic.v1 import BaseModel, Field, validator
from typing import Optional, List
from functions.funtions import connection_db,connection_db_procedure,crear_en_excel,create_sql,send_email

class ConciliacionSchema(BaseModel):
    proveedor: str = Field(description="Código del proveedor")
    fecha_inicio: str = Field(description="Fecha inicio (DD/MM/YYYY, YYYY-MM-DD o DDMMYYYY)")
    fecha_fin: str = Field(description="Fecha fin (DD/MM/YYYY, YYYY-MM-DD o DDMMYYYY)")
    items: Optional[List[str]] = Field(default=None, description="Lista de items a conciliar. Si se omite, se concilian TODOS los items del proveedor (PRIMARY_SUPP_IND='Y')")

    @validator("fecha_inicio", "fecha_fin", pre=True)
    def limpiar_formato_fecha(cls, v):
        if isinstance(v, str):
            return v.replace("/", "").replace("-", "").replace(".", "").strip()
        return v

    @validator("items", pre=True)
    def limpiar_items(cls, v):
        if not v: return None
        return [str(i).strip() for i in v if str(i).strip()]
        
def limpiar_archivos_viejos(directorio, prefijo="Data-inv-proveedor"):
    """Elimina todos los archivos que comiencen con el prefijo indicado en el directorio."""
    try:
        if os.path.exists(directorio):
            for archivo in os.listdir(directorio):
                if archivo.startswith(prefijo):
                    ruta_completa = os.path.join(directorio, archivo)
                    if os.path.isfile(ruta_completa):
                        os.remove(ruta_completa)
                        print(f"Archivo viejo eliminado: {archivo}")
    except Exception as e:
        print(f"⚠️ No se pudo realizar la limpieza de archivos: {e}")
        
def ejecutar_fuciones(dsn_alias,query,nombre_archivo,nombre_hoja):
    head, body=connection_db(dsn_alias,query,"Y")
    crear_en_excel(nombre_archivo, nombre_hoja, head, body)

def agrugar_sumar(df,col_agrupar,mapa_columnas):
    columnas_a_sumar = list(mapa_columnas.keys())
    # 2. Realiza el groupby y la suma usando esa lista
    resumen = df.groupby(col_agrupar)[columnas_a_sumar].sum().reset_index()
    # 3. Renombra las columnas usando el mismo diccionario
    resumen = resumen.rename(columns=mapa_columnas)
    return resumen

def obtener_ultimo_dia_mes_anterior(fecha):
    fecha_dt = datetime.strptime(fecha, '%Y%m%d')
    # 2. Obtener el primer día del mes de la fecha de partida
    # Reemplazamos el día por '1'
    primer_dia_del_mes = fecha_dt.replace(day=1)
    # 3. Restar un día para obtener el último día del mes anterior
    ultimo_dia_mes_anterior_dt = primer_dia_del_mes - timedelta(days=1)
    # Opcional: Darle formato de salida (por ejemplo, YYYY-MM-DD o YYYYMMDD)
    ultimo_dia_mes_anterior_str = ultimo_dia_mes_anterior_dt.strftime('%Y%m%d')
    return ultimo_dia_mes_anterior_str


def obtener_ultimos_dias_mes(fi_norm_str):
    """
    Calcula el último día de cada mes desde una fecha de inicio hasta la fecha actual.
    Args:
        fi_norm_str (str): La fecha de inicio en formato 'YYYYMMDD'.
    Returns:
        list: Una lista de objetos de fecha (date) que representan el último día de cada mes.
    """
    try:
        # Convierte la cadena de texto a un objeto de fecha
        fecha_actual = datetime.strptime(fi_norm_str, '%Y%m%d').date()
    except ValueError:
        return "Formato de fecha inválido. Por favor, use 'YYYYMMDD'."

    fecha_hoy = datetime.now().date()
    ultimos_dias = []

    # Itera mes por mes hasta llegar a la fecha actual
    while fecha_actual <= fecha_hoy:
        # Encuentra el último día del mes actual
        _, ultimo_dia_del_mes = calendar.monthrange(fecha_actual.year, fecha_actual.month)
        ff_norm_mes = datetime(fecha_actual.year, fecha_actual.month, ultimo_dia_del_mes).date()

        # Solo añade la fecha si está dentro del rango (hasta hoy)
        if ff_norm_mes <= fecha_hoy:
            ultimos_dias.append(ff_norm_mes)
        else:
            # Si el último día del mes es futuro, no se añade y se detiene
            break
        # Avanza al primer día del mes siguiente para continuar la iteración
        primer_dia_mes_siguiente = ff_norm_mes + timedelta(days=1)
        fecha_actual = primer_dia_mes_siguiente

    return ultimos_dias

def normalizar_fecha(fecha_str):
    if not fecha_str: return None, "Fecha vacía"
    fecha_str = fecha_str.strip().replace("/", "").replace("-", "").replace(".", "")
    for fmt in ["%d%m%Y", "%Y%m%d"]:
        try:
            fecha = datetime.strptime(fecha_str, fmt)
            return fecha.strftime("%Y%m%d"), None
        except ValueError: continue
    return None, "Formato inválido"


# ============================================================
# FUNCIONES NUEVAS: validación de proveedor/items y preview
# ============================================================
def obtener_items_proveedor(proveedor):
    """Trae todos los items primarios del proveedor desde item_supplier."""
    sql = f"SELECT ITEM FROM item_supplier WHERE supplier = {proveedor} AND PRIMARY_SUPP_IND = 'Y'"
    head, body = connection_db("rms-qa", sql, "Y")
    # body es lista de filas; ITEM es la primera (y única) columna
    return [str(fila[0]).strip() for fila in body if fila and fila[0] is not None]


def validar_proveedor(proveedor):
    """Verifica que el proveedor exista en sups. Devuelve (existe, nombre)."""
    sql = f"SELECT SUPPLIER, SUP_NAME FROM sups WHERE SUPPLIER = {proveedor}"
    head, body = connection_db("rms-qa", sql, "Y")
    if not body:
        return False, None
    return True, str(body[0][1]).strip()


def validar_items(items):
    """
    Valida items contra item_master.
    Devuelve (items_validos, items_invalidos, mapa_desc) donde mapa_desc = {item: ITEM_DESC}.
    """
    items_sql = ",".join([f"'{i}'" for i in items])
    sql = f"SELECT ITEM, ITEM_DESC FROM item_master WHERE ITEM IN ({items_sql})"
    head, body = connection_db("rms-qa", sql, "Y")

    mapa_desc = {str(fila[0]).strip(): str(fila[1]).strip() for fila in body if fila}
    items_validos = list(mapa_desc.keys())
    items_invalidos = [i for i in items if i not in items_validos]
    return items_validos, items_invalidos, mapa_desc


@tool("solicitar_conciliacion_inventario", args_schema=ConciliacionSchema)
def solicitar_conciliacion_inventario(proveedor: str, fecha_inicio: str, fecha_fin: str, items: Optional[List[str]] = None) -> dict:
    """
    Ejecuta el proceso completo de conciliación de inventario, genera un reporte Excel
    con datos de RMS, RWMS y FTS, y devuelve la confirmación del archivo generado.
    Si no se envían items, concilia TODOS los items primarios del proveedor.
    """
    # --- 1. NORMALIZACIÓN Y VALIDACIÓN ---
    fi_norm, err1 = normalizar_fecha(fecha_inicio)
    ff_norm, err2 = normalizar_fecha(fecha_fin)

    if err1 or err2:
        return {"mensaje": f"Error en fechas: {err1 or err2}"}

    fi_dt = datetime.strptime(fi_norm, "%Y%m%d")
    ff_dt = datetime.strptime(ff_norm, "%Y%m%d")
    hoy = datetime.today().replace(hour=0, minute=0, second=0, microsecond=0)
    ayer = hoy - timedelta(days=1)

    if fi_dt.day != 1:
        return {"mensaje": "La fecha_inicio de la conciliación debe ser siempre el día 01 del mes. Corrija la fecha e intente nuevamente."}

    # fecha_fin debe ser el último día de su mes O ayer
    _, ultimo_dia_ff = calendar.monthrange(ff_dt.year, ff_dt.month)
    es_fin_de_mes = ff_dt.day == ultimo_dia_ff
    es_ayer = ff_dt.date() == ayer.date()

    if not (es_fin_de_mes or es_ayer):
        return {"mensaje": f"La fecha_fin de la conciliación debe ser el último día del mes ({ff_dt.year}{ff_dt.month:02d}{ultimo_dia_ff:02d}) o ayer ({ayer.strftime('%Y%m%d')}). Corrija la fecha e intente nuevamente."}

    # --- 1.B VALIDACIÓN DE PROVEEDOR ---
    try:
        existe_pro, nombre_pro = validar_proveedor(proveedor)
    except Exception as e:
        return {"mensaje": f"❌ Error validando proveedor: {str(e)}"}

    if not existe_pro:
        return {"mensaje": f"El proveedor {proveedor} no existe en SUPS. Verifique el código."}

    # --- 1.C OBTENER ITEMS (si no se enviaron) ---
    if not items:
        try:
            items = obtener_items_proveedor(proveedor)
        except Exception as e:
            return {"mensaje": f"❌ Error obteniendo items del proveedor: {str(e)}"}

        if not items:
            return {"mensaje": f"El proveedor {proveedor} ({nombre_pro}) no tiene items primarios (PRIMARY_SUPP_IND='Y')."}

    # --- 1.D PREVISUALIZACIÓN / VALIDACIÓN DE ITEMS ---
    try:
        items_validos, items_invalidos, mapa_desc = validar_items(items)
    except Exception as e:
        return {"mensaje": f"❌ Error validando items: {str(e)}"}

    if not items_validos:
        return {
            "mensaje": f"Ninguno de los items existe en ITEM_MASTER. Items recibidos: {', '.join(items)}",
            "items_invalidos": items_invalidos
        }

    # Solo seguimos con los items válidos
    items = items_validos

    # Preview que se devuelve para que el usuario revise antes/después de procesar
    preview = {
        "proveedor": f"{proveedor} - {nombre_pro}",
        "total_items_validos": len(items_validos),
        "items_validos": [{"item": i, "descripcion": mapa_desc.get(i, "")} for i in items_validos],
        "items_invalidos": items_invalidos,
        "periodo": f"{fi_norm} al {ff_norm}"
    }
    

    # --- 2. PREPARACIÓN DE VARIABLES PARA QUERIES ---
    items_sql = ",".join([f"'{i}'" for i in items])
    fi_norm_inv = (fi_dt - timedelta(days=1)).strftime('%Y%m%d')
    nombre_archivo = f'Data-inv-proveedor-{proveedor}-{fi_norm}-{ff_norm}.xlsx'

    # Carpeta contenedora
    carpeta_templates = "./templates_excel"
    ruta_fisica = f"{carpeta_templates}/{nombre_archivo}"
    os.makedirs(carpeta_templates, exist_ok=True)

    # ============================================================
    # ������ AQUÍ HACES LA LIMPIEZA AUTOMÁTICA AL INICIAR
    # ============================================================
    limpiar_archivos_viejos(carpeta_templates, prefijo="Data-inv-proveedor")

    # ELIMINADO: df_excel.to_excel(ruta_fisica, index=False) porque df_excel no existe y lanza error

    try:
        # Obtener nombre del proveedor para el encabezado
        celda_pro, proveedor_name = connection_db("rms-qa", f"SELECT REPLACE(SUPPLIER || ' - ' || SUP_NAME, '[/|''|\]', ' ') as PROVEEDOR FROM SUPS WHERE SUPPLIER = {proveedor}","Y")

        # --- 3. EJECUCIÓN DE QUERIES (RMS, RWMS, FTS) ---
        queries = {
          ("rms-qa", "INV_FINAL_RMS"): f"SELECT ITEM, LOC, AV_COST, UNIT_COST, (COALESCE(STOCK_ON_HAND, 0) + COALESCE(IN_TRANSIT_QTY, 0)) AS STOCK_ON_HAND FROM ITEM_LOC_SOH WHERE item in ({items_sql})",
          ("rms-qa", "UNI_TOLERANCIA"): f"SELECT * FROM ftd_ppv_ordhead a, ftd_ppv_orddetail b WHERE a.order_no = b.order_no AND a.status = 'A' AND a.SUPPLIER={proveedor} AND b.ITEM in ({items_sql})",
          ("rms-qa", "INV_INICIAL"): f"SELECT * FROM ftd_ppv_item_loc_soh_eom_hist WHERE EOM_DATE = TO_DATE('{fi_norm_inv}', 'YYYYMMDD') AND item IN ({items_sql})",
          ("rwms-qa", "UNI_RECIBIDAS_CENDIS"): f"select FACILITY_ID, APPT_NBR, PO_NBR, ITEM_ID as ITEM, UNIT_QTY, RECEIPT_XACTN_TYPE, RECEIPT_DATE, RECEIPT_NBR, TRANSACTION_TS, ASN_NBR, USER_ID, DEST_ID, CONTAINER_ID, DISTRO_NBR, DISTRO_DOC_TYPE, TO_DISPOSITION, FROM_DISPOSITION, TO_TROUBLE_CODE, FROM_TROUBLE_CODE, TO_WIP_CODE, FROM_WIP_CODE, PUB_STATUS, EXPECTED_WEIGHT, FILE_ID, CONFIRM_TS, TRANS_ERROR, PUB_SEQ, SCHD_NBR from receipt_to_upload_his where item_id  in ({items_sql}) and ASN_NBR is null and RECEIPT_DATE >= TO_DATE('{fi_norm}', 'YYYYMMDD') and RECEIPT_DATE <= TO_DATE('{ff_norm}', 'YYYYMMDD')",
          ("rms-qa", "DEVOLUCIONES"): f"SELECT * FROM ftd_ppv_tran_data_hist_head_h WHERE tran_code = 24 AND tran_date >= TO_DATE('{fi_norm}', 'YYYYMMDD') AND tran_date <= TO_DATE('{ff_norm}', 'YYYYMMDD') AND item IN ({items_sql}) AND location = 2901",
          ("fts-utility-qa","UNI_OC_700"):f"select * from ordhead a , orddetail b where a.order_no = b.order_no  and b.item  in ({items_sql}) and  trunc(a.CLOSE_DATE)  >=  TO_DATE('{fi_norm}', 'YYYYMMDD') and trunc(a.CLOSE_DATE)   <= TO_DATE('{ff_norm}', 'YYYYMMDD') and a.order_no  not in (select order_no from ftd_ppv_ordhead@BI_FTS2RMS) and po_type = 7000",
          ("fts-utility-qa","UNI_FACTURADAS_PRO"): f"SELECT a.ORDER_NO, LISTAGG(a.INVOICE_NO, ' / ') WITHIN GROUP (ORDER BY a.INVOICE_NO) AS INVOICE_NOS, a.SUPPLIER, a.SUPPLIER_NAME, a.VENDOR_TYPE, a.STORE, a.ORDER_DATE, a.RECEIVE_DATE, MAX(a.TOTAL_COST_ORDERED) as TOTAL_COST_ORDERED, SUM(a.TOTAL_COST_RECEIVED) as TOTAL_COST_RECEIVED, MAX(a.TOTAL_COST_DISCOUNT) as TOTAL_COST_DISCOUNT, b.ITEM, b.VAT_CODE, b.VAT_CODE_RATE, b.QTY_RECEIVED FROM invoice_head a JOIN invoice_detail b ON (a.ORDER_NO = b.ORDER_NO) WHERE a.INVOICE_TYPE = 'F' AND b.item IN ({items_sql}) AND A.ORDER_NO IN ( SELECT a.ORDER_NO FROM ordhead a, orddetail b WHERE a.order_no = b.order_no AND b.item IN ({items_sql}) AND TRUNC(a.CLOSE_DATE) >= TO_DATE('{fi_norm}', 'YYYYMMDD') AND TRUNC(a.CLOSE_DATE) <= TO_DATE('{ff_norm}', 'YYYYMMDD')  AND COMMENT_DESC IS NOT NULL AND po_type = 7000 ) GROUP BY a.ORDER_NO, a.SUPPLIER, a.SUPPLIER_NAME, a.VENDOR_TYPE, a.STORE, a.ORDER_DATE, a.RECEIVE_DATE, b.ITEM, b.VAT_CODE, b.VAT_CODE_RATE,b.QTY_RECEIVED ORDER BY a.ORDER_NO",
          ("fts-ftretail-qa","OC_GENERADA_FTD"):f"select a.ORDER_NO,a.SUPPLIER,a.CLOSE_DATE, a.STATUS,a.PO_TYPE, a.PO_TYPE_DESC,a.COMMENT_DESC, b.ITEM ITEM,b.PHYSICAL_QTY_ORDERED ,UNIT_COST from ordhead  a  , orddetail b where a.order_no = b.order_no and b.item  in  ({items_sql}) and  trunc(a.CLOSE_DATE)  >=  TO_DATE('{fi_norm}', 'YYYYMMDD') and trunc(a.CLOSE_DATE)   <= TO_DATE('{ff_norm}', 'YYYYMMDD')   and COMMENT_DESC is not null and  po_type = 7000"
        }

        # Pasamos ruta_fisica en lugar de nombre_archivo
        for (db_alias, hoja), sql in queries.items():
            ejecutar_fuciones(db_alias, sql, ruta_fisica, hoja)

        # Lógica especial para INV_FINAL
        if ff_dt.date() == ayer.date():
            inv_final_sql = f"SELECT * FROM ftd.FTD_PPV_ITEM_LOC_SOH WHERE item IN ({items_sql})"
        else:
            inv_final_sql = f"SELECT * FROM ftd_ppv_item_loc_soh_eom_hist WHERE EOM_DATE = TO_DATE('{ff_norm}', 'YYYYMMDD') AND item IN ({items_sql})"

        # Pasamos ruta_fisica
        ejecutar_fuciones("rms-qa", inv_final_sql, ruta_fisica, "INV_FINAL")

        print('aqui-1--')
        df_inicial = pd.read_excel(ruta_fisica, sheet_name="INV_INICIAL")
        col_df_inicial = {"STOCK_ON_HAND": "INV_INICIAL_TOTAL", "OWN_STOCK_ON_HAND": "INV_INICIAL_FTD", "SUPPLIER_STOCK_ON_HAND": "INV_INICIAL_PRO"}

        print('aqui-2--')
        df_final = pd.read_excel(ruta_fisica, sheet_name="INV_FINAL")
        col_df_final = {"STOCK_ON_HAND": "INV_FINAL_TOTAL", "OWN_STOCK_ON_HAND": "INV_FINAL_FTD", "SUPPLIER_STOCK_ON_HAND": "INV_FINAL_PRO"}

        print('aqui---3')
        df_final_rms = pd.read_excel(ruta_fisica, sheet_name="INV_FINAL_RMS")
        col_df_final_rms = {"STOCK_ON_HAND": "INV_FINAL_RMS"}

        print('aqui--4-')
        df_tolerancia = pd.read_excel(ruta_fisica, sheet_name="UNI_TOLERANCIA")
        col_df_tolerancia = {"QUANTITY": "UNI_TOLERANCIA"}

        print('aqui---5')
        df_uni_rec_cendis = pd.read_excel(ruta_fisica, sheet_name='UNI_RECIBIDAS_CENDIS')
        col_df_uni_rec_cendis = {"UNIT_QTY": "UNI_RECIBIDAS_CENDIS"}

        print('aqui--6-')
        df_uni_oc_fac = pd.read_excel(ruta_fisica, sheet_name='OC_GENERADA_FTD')
        col_uni_oc_fac = {"PHYSICAL_QTY_ORDERED": "OC_GENERADA_FTD"}

        print('aqui-7--')
        df_uni_fac = pd.read_excel(ruta_fisica, sheet_name='UNI_FACTURADAS_PRO')
        col_uni_fac = {"QTY_RECEIVED": "UNI_FACTURADAS_PRO"}

        print('aqui--8-')
        df_uni_oc_700 = pd.read_excel(ruta_fisica, sheet_name='UNI_OC_700')
        col_uni_oc_700 = {"PHYSICAL_QTY_ORDERED": "UNI_OC_700"}

        df_devoluciones = pd.read_excel(ruta_fisica, sheet_name='DEVOLUCIONES')
        col_devoluciones = {"UNITS": "DEVOLUCIONES"}

        try:
            # --- 1. Procesar  Leer las hojas
            resumen_inicial=agrugar_sumar(df_inicial,"ITEM",col_df_inicial)
            resumen_final=agrugar_sumar(df_final,"ITEM",col_df_final)
            resumen_final_rms=agrugar_sumar(df_final_rms,"ITEM",col_df_final_rms)
            resumen_tolerancia=agrugar_sumar(df_tolerancia,"ITEM",col_df_tolerancia)
            resumen_uni_rec_cendis=agrugar_sumar(df_uni_rec_cendis,"ITEM",col_df_uni_rec_cendis)
            resumen_uni_oc_fac=agrugar_sumar(df_uni_oc_fac,"ITEM",col_uni_oc_fac)
            resumen_uni_oc_700=agrugar_sumar(df_uni_oc_700,"ITEM",col_uni_oc_700)
            resumen_devoluciones=agrugar_sumar(df_devoluciones,"ITEM",col_devoluciones)
            resumen_uni_fac=agrugar_sumar(df_uni_fac,"ITEM",col_uni_fac)

            # --- 4. Combinar (Merge) todos los resúmenes ---
            df_resumen = resumen_inicial
            df_resumen = pd.merge(df_resumen, resumen_final, on="ITEM", how="outer")
            df_resumen = pd.merge(df_resumen, resumen_final_rms, on="ITEM", how="outer")
            df_resumen = pd.merge(df_resumen, resumen_uni_oc_fac, on="ITEM", how="outer")
            df_resumen = pd.merge(df_resumen, resumen_uni_fac, on="ITEM", how="outer")
            df_resumen = pd.merge(df_resumen, resumen_uni_rec_cendis, on="ITEM", how="outer")
            df_resumen = pd.merge(df_resumen, resumen_uni_oc_700, on="ITEM", how="outer")
            df_resumen = pd.merge(df_resumen, resumen_tolerancia, on="ITEM", how="outer")
            df_resumen = pd.merge(df_resumen, resumen_devoluciones, on="ITEM", how="outer")

            # --- 5. Limpieza Final ---
            df_resumen = df_resumen.fillna(0)

            # --- 6. Guardar el resultado ---
            libro = openpyxl.load_workbook(ruta_fisica) # Usamos ruta_fisica
            if "Sheet" in libro.sheetnames:
                hoja_a_renombrar = libro["Sheet"]
                hoja_a_renombrar.title = "RESUMEN"

            libro.save(ruta_fisica) # Guardamos en ruta_fisica
            print('Libro guardado')

            # Usamos ruta_fisica
            with pd.ExcelWriter(ruta_fisica, engine="openpyxl", mode='a', if_sheet_exists='replace') as writer:
                df_resumen.to_excel(writer, sheet_name="RESUMEN", index=False, startrow=3)
                ws = writer.sheets['RESUMEN']

                header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
                header_font = Font(color="FFFFFF", bold=True)
                border_style = Side(border_style="thin", color="CCCCCC")
                cell_border = Border(left=border_style, right=border_style, top=border_style, bottom=border_style)
                center_align = Alignment(horizontal='center')

                # 3. Asignar Títulos en la Fila 1 (Encabezado superior)
                celdas_titulo = {'A1': f"{celda_pro[0]}:{proveedor_name[0][0]}",'A2': f"PERIODO {fi_norm} AL {ff_norm}",'O4': "INICIAL + RECIBIDAS",'P4': "UNI TOTALES-FACTURADAS", 'Q4': "TEORICO VS SISTEMAS"}
                celdas_formulas= {'O5': '=(D5+K5)','P5':'=(O5-I5-N5)', 'Q5':'=(P5-G5)'}

                for celda, valor in celdas_formulas.items():
                    ws[celda] = valor

                for celda, valor in celdas_titulo.items():
                    ws[celda] = valor
                    ws[celda].font = header_font
                    ws[celda].fill = header_fill
                    ws[celda].border = cell_border
                    ws[celda].alignment = center_align

                columnas = df_resumen.columns

                for i, col_name in enumerate(columnas):
                    cell_ref = ws.cell(row=4, column=i + 1)
                    cell_ref.font = header_font
                    cell_ref.fill = header_fill
                    cell_ref.border = cell_border
                    cell_ref.alignment = center_align

            print(f"¡Éxito! El archivo ha sido creado con la hoja 'Resumen' en {ruta_fisica}.")

        except FileNotFoundError:
            print(f"Error: No se pudo encontrar el archivo '{ruta_fisica}'.")
            print("Asegúrate de que el nombre del archivo es correcto y está en la misma carpeta que el script.")
        except KeyError as e:
            print(f"Error: No se encontró la columna o la hoja {e}.")
            print("Por favor, revisa que los nombres de las hojas y las columnas en el script coincidan con tu archivo Excel.")
        except Exception as e:
            print(f"Ocurrió un error inesperado: {e}")

        return {
        "mensaje": f"Archivo generado: {nombre_archivo}. Se procesaron {len(items)} items válidos. El reporte incluye las hojas de datos y el panel de RESUMEN.",
        "preview": preview,
        "download_file": nombre_archivo # Si tu endpoint de descarga necesita la ruta exacta, cámbialo a 'ruta_fisica'
    }

    except Exception as e:
        print(f"❌ Error durante la ejecución: {str(e)}")
        return {"mensaje": f"❌ Error durante la ejecución: {str(e)}"}