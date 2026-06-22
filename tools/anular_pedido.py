import json
from datetime import datetime
from typing import List, Optional
from langchain.tools import tool
from pydantic.v1 import BaseModel, Field
from functions.funtions import connection_db, connection_db_procedure,run_bot_automic

# =============================================
# MODELOS PYDANTIC
# =============================================
class PrevisualizarOrdenInput(BaseModel):
    numeros_documentos: List[str] = Field(
        description="Lista de números de órdenes o distros que se desean buscar (ej. ['39340327', '39340328'])."
    )
    tipo_documento: str = Field(
        default="orden",
        description="El tipo de documento, puede ser 'orden' o 'distro'."
    )

class EjecutarAnulacionInput(BaseModel):
    numeros_documentos: List[str] = Field(
        description="Lista de números de órdenes o distros a anular de manera masiva."
    )
    tipo_documento: str = Field(
        default="orden",
        description="El tipo de documento ('orden' o 'distro')."
    )

# =============================================
# TOOL 1: PREVISUALIZAR Y PEDIR CONFIRMACIÓN
# =============================================
@tool("previsualizar_orden_para_anular", args_schema=PrevisualizarOrdenInput)
def previsualizar_orden_para_anular(numeros_documentos: List[str], tipo_documento: str = "orden") -> str:
    """
    Busca el resumen de una o varias órdenes/distros en la base de datos ordhead.
    Úsala SIEMPRE cuando el usuario indique una lista de documentos a eliminar o anular.
    """
    print(f"--- Herramienta activada: Buscando {tipo_documento}s {numeros_documentos} ---")
    
    # Formatear la lista para la cláusula SQL IN (ej: '39340327', '39340328')
    documentos_str = ", ".join(f"'{doc.strip()}'" for doc in numeros_documentos)
    
    sql_query = f"""
        select SUPPLIER, STORE, ORDER_NO, STATUS, CREATE_DATE 
        from rehub.order_head 
        where ORDER_NO IN ({documentos_str})
    """
    
    try:
        head, body = connection_db("bdos-rehub-qa", sql_query, heading="Y")

        if not body:
            return f"No se encontró ninguna {tipo_documento} con los números provistos {numeros_documentos} en la base de datos."
            
        # Construir el resumen iterando por cada fila encontrada
        resumen_total = f"**Resumen de los documentos ({tipo_documento.capitalize()}s) encontrados:**\n\n"
        ordenes_encontradas = []
        
        for fila in body:
            ordenes_encontradas.append(str(fila[2]))
            resumen_total += (
                f"▪️ **{tipo_documento.capitalize()} No: {fila[2]}**\n"
                f"  - Proveedor (Supplier): {fila[0]}\n"
                f"  - Tienda (Store): {fila[1]}\n"
                f"  - Estado actual (Status): {fila[3]}\n"
                f"  - Fecha de creación: {fila[4]}\n"
                f"-----------------------------------------\n"
            )
        
        # Identificar si hubo alguna orden solicitada que no se encontró
        no_encontrados = list(set(numeros_documentos) - set(ordenes_encontradas))
        if no_encontrados:
            resumen_total += f"⚠️ **Atención:** No se encontraron registros para: {', '.join(no_encontrados)}\n\n"
            
        return (
            f"{resumen_total}\n"
            f"IMPORTANTE PARA EL ASISTENTE: Dile al usuario lo siguiente: "
            f"'He encontrado estos documentos. ¿Estás completamente seguro de que deseas anularlos? Responde SI para proceder'."
        )
        
    except Exception as e:
        return f"Error al consultar la base de datos: {str(e)}"

# =============================================
# TOOL 2: EJECUTAR ANULACIÓN (INSERTAR JSON MULTIPLE)
# =============================================
# =============================================
# TOOL 2: EJECUTAR ANULACIÓN
# =============================================
@tool("ejecutar_anulacion_orden", args_schema=EjecutarAnulacionInput)
def ejecutar_anulacion_orden(numeros_documentos: List[str], tipo_documento: str = "orden") -> str:
    """
    Anula una lista de órdenes o distros insertar la información en formato JSON en la base de datos.
    Úsala SOLO DESPUÉS de que el usuario haya confirmado explícitamente que desea proceder.
    """
    print(f"--- Herramienta activada: Anulando masivamente {tipo_documento}s {numeros_documentos} ---")
    
    # 1. Crear la estructura mandando el arreglo completo en el JSON
    datos_anulacion = {
        "orders": [str(doc).strip() for doc in numeros_documentos]
    }
    
    # 2. Convertir a string JSON
    json_para_bd = json.dumps(datos_anulacion)
    
    try:
        # 3. Enviar el lote a la base de datos bdos-utility-qa
        resultado = connection_db_procedure(
            "bdos-utility-qa",
            "UTILITY.SP_INSERT_PYTHON_CONTROL",
            "cancel_order.py",
            json_para_bd,
            datetime.now()
        )
        
        # 4. Se ejecuta el bot de Automic en segundo plano (antes del return)
        run_bot_automic()
        
        # 5. Mensaje de retorno original tal cual lo tenías
        documentos_procesados = ", ".join(numeros_documentos)
        return (
            f"✅ El lote de {tipo_documento}s ({documentos_procesados}) ha sido registrado. "
            f"Una vez se realice el ajuste se notificará por correo."
        )

    except Exception as e:
        return f"❌ Error al intentar registrar la anulación masiva en la base de datos: {str(e)}"