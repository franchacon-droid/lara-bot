# tools.py
import os
import json
import socket
import cx_Oracle
import openpyxl
import pandas as pd
from langchain.tools import tool
from datetime import datetime, timedelta
from functions.funtions import connection_db,connection_db_procedure,crear_en_excel,create_sql,send_email


@tool("cargar_uda")
def cargar_uda(filepath: str) -> str:
    """
    Esta función lee el Excel, detecta los encabezado del archivo y si tiene ITEM, UDA_ID y UDA_VALUE carga la informacion en la base de datos.
    Usa esta herramienta cuando recibas una RUTA DE ARCHIVO (filepath).  
    """
    try:
        print(f"--- Herramienta activada. Leyendo archivo: {filepath}")
        
        # 1. El agente (la herramienta) lee el archivo
        df = pd.read_excel(filepath, engine='openpyxl')
        
        # 2. Validación / Limpieza automática
        if df.empty:
            return "El archivo está vacío."
            
        # Normalizar encabezados (minusculas, sin espacios)
        df.columns = [str(c).strip().lower().replace(' ', '_') for c in df.columns]
        
        print(f"Columnas detectadas: {list(df.columns)}")
        now = datetime.now()
        tomorrow = now + timedelta(days=1)
        scheduled_time = tomorrow.replace(hour=5, minute=0, second=0, microsecond=0)
        
        # 3. Convertir todo el DataFrame a JSON String para Oracle
        # orient='records' genera: [{"col1":val, "col2":val}, {...}]
        json_para_bd = df.to_json(orient='records', date_format='iso')
        print(json_para_bd)
        # 4. Enviar a Base de Datos
        # Aquí es donde 'usamos la información del archivo' para impactar la BD
        #resultado =connection_db_procedure('rms-qa', "sp_InsertarUDAItemStg", json_para_bd)
        res = connection_db_procedure("bdos-utility-qa","UTILITY.SP_INSERT_PYTHON_CONTROL","update_uda.py",json_para_bd,scheduled_time)
        print(res)
        os.remove(filepath)
        return f"Archivo procesado exitosamente. {len(df)} registros enviados. Respuesta del servidor: {resultado}"

    except FileNotFoundError:
        return f"Error: No pude encontrar el archivo en la ruta {filepath}."
    except Exception as e:
        return f"Error procesando el archivo excel: {str(e)}"
    
