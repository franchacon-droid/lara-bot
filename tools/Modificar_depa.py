"""
Tool LangChain: recibe un excel de ajuste de pedidos, valida las columnas,
arma el JSON con los registros y lo encola en SCRIPT_EXECUTION_CONTROL
para que el script worker lo procese mas tarde.

NO ejecuta el SP de ajuste directamente.
NO solicita correo: el destinatario de la notificacion vive fijo en el
worker (procesar_modificacion_pedidos.py).
"""

import os
import json
from datetime import datetime
import pandas as pd
from langchain.tools import tool
from pydantic.v1 import BaseModel, Field
from functions.funtions import connection_db,connection_db_procedure,run_bot_automic


# =============================================
# SCHEMA DEL TOOL
# =============================================
class ModificarPedidoInput(BaseModel):
    filepath: str = Field(description="Ruta absoluta del archivo Excel a procesar.")

# =============================================
# TOOL
# =============================================
@tool("modificar_pedido", return_direct=True)
def modificar_pedido(filepath: str) -> str:
    """
    Encola un ajuste de pedidos en SCRIPT_EXECUTION_CONTROL.
    Recibe un Excel con columnas ORDER_NO, ITEM y ASIGNADO; valida;
    construye un JSON con los registros e inserta una fila pendiente
    (PROCESSED='N'). Una vez cargada la informacion indica un resumen de los que se inserto
    e indica que se le notificara por correo una vez se realice el ajuste.
    """
    try:
        print(f"--- Tool 'modificar_pedido' activada. Leyendo: {filepath}")

        # --- 1. Leer Excel ---------------------------------------------
        df = pd.read_excel(filepath, engine="openpyxl")
        if df.empty:
            return "El archivo esta vacio."

        df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
        print(f"Columnas detectadas: {list(df.columns)}")

        # --- 2. Validar columnas requeridas ----------------------------
        requeridas = {"order_no", "item", "asignado"}
        if not requeridas.issubset(df.columns):
            faltan = requeridas - set(df.columns)
            return (
                f"Error: el archivo no cumple con los datos requeridos. "
                f"Faltan columnas: {', '.join(c.upper() for c in faltan)}"
            )

        df_filtrado = df[list(requeridas)].astype(str)
        registros = df_filtrado.to_dict(orient="records")
        if not registros:
            return "El archivo no tiene filas con datos."

        # --- 3. Armar payload JSON -------------------------------------
        payload = {
            "records": registros
        }
        payload_json = json.dumps(payload, ensure_ascii=False)

        # --- 4. Insertar en la cola SCRIPT_EXECUTION_CONTROL -----

        result = connection_db_procedure(
            "bdos-utility-qa",
            "UTILITY.SP_INSERT_PYTHON_CONTROL",
            "modify_orders.py",
            payload_json,
            datetime.now()
        )
        print(result)
        rows_inserted = (
            result[1]
            if isinstance(result, tuple) and len(result) == 2 and result[0] is None
            else 1
        )

        # --- 5. Limpieza del archivo de entrada ------------------------
        if os.path.exists(filepath):
            os.remove(filepath)
        run_bot_automic()    
        resumen = (
    f" Archivo cargado correctamente.\n\n"
    f" Resumen de la carga:\n"
    f"    Líneas leídas del Excel: {len(df)}\n"
    f"    Líneas válidas insertadas: {len(registros)}\n"
    f" Una vez su solicitud se procese, se enviará un correo "
    f"con el detalle al equipo correspondiente."
)
        return resumen    
        

    except FileNotFoundError:
        return f"Error: no se encontro el archivo en {filepath}."
    except Exception as e:
        return f"Error procesando el excel: {e}"
