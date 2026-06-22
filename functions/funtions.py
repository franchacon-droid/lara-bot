import socket
import cx_Oracle
import logging
import smtplib
import os
import json
import base64
import requests
import pandas as pd
import openpyxl
from datetime import datetime, timedelta,date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from openpyxl import Workbook
from openpyxl import load_workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side

# Diccionario basado en tu lista de Farmatodo
DB_CONFIG = {
    "rms-qa": {"host": "dlved304.farmatodo.com", "port": 1521},
    "rms-ftd-qa": {"host": "dlved304.farmatodo.com", "port": 1521},
    "rms-odi-qa": {"host": "dlved304.farmatodo.com", "port": 1521},
    "rwms-qa": {"host": "wms-ve-scan3.farmatodo.com", "port": 1521},
    "rwms-ftd-qa": {"host": "wms-ve-scan3.farmatodo.com", "port": 1521},
    "rwms-odi-qa": {"host": "wms-ve-scan3.farmatodo.com", "port": 1521},
    "rwms-utility-qa": {"host": "wms-ve-scan3.farmatodo.com", "port": 1521},
    "fts-ftretail-qa": {"host": "fts-ve-scan3.farmatodo.com", "port": 1521},
    "fts-utility-qa": {"host": "fts-ve-scan3.farmatodo.com", "port": 1521},
    "fts-odi-qa": {"host": "fts-ve-scan3.farmatodo.com", "port": 1521},
    "ftd-staging-qa": {"host": "fts-ve-scan3.farmatodo.com", "port": 1521},
    "sim-qa": {"host": "dlved341.farmatodo.com", "port": 1521},
    "sim-odi-qa": {"host": "dlved341.farmatodo.com", "port": 1521},
    "xcenter-qa": {"host": "xoffice-ve-scan3.farmatodo.com", "port": 1521},
    "repquue-qa": {"host": "xoffice-ve-scan3.farmatodo.com", "port": 1521},
    "xadmin-qa": {"host": "xoffice-ve-scan3.farmatodo.com", "port": 1521},
    "bdos-qa": {"host": "dlved312.farmatodo.com", "port": 1521},
    "bdos-rehub-qa": {"host": "dlved312.farmatodo.com", "port": 1521},
    "bdos-utility-qa": {"host": "dlved312.farmatodo.com", "port": 1521},
    "bdos-odi-qa": {"host": "dlved312.farmatodo.com", "port": 1521},
    "bdos-labeling-qa": {"host": "dlved312.farmatodo.com", "port": 1521},
    "bdos-rehub-ve-qa": {"host": "dlved312.farmatodo.com", "port": 1521},
    "app-support-atomqa-qa": {"host": "atom-ve-scan3.farmatodo.com", "port": 1521},
     
     
    "rms-prd": {"host": "mom-scan0-ve.farmatodo.com", "port": 1521},
    "rms-ftd-prd": {"host": "mom-scan0-ve.farmatodo.com", "port": 1521},
    "rms-odi-prd": {"host": "mom-scan0-ve.farmatodo.com", "port": 1521},
    "rwms-prd": {"host": "wms-scan0-ve.farmatodo.com", "port": 1521},
    "rwms-ftd-prd": {"host": "wms-scan0-ve.farmatodo.com", "port": 1521},
    "rwms-odi-prd": {"host": "wms-scan0-ve.farmatodo.com", "port": 1521},
    "rwms-utility-prd": {"host": "wms-scan0-ve.farmatodo.com", "port": 1521},
    "xce_datagar-prd": {"host": "10.234.14.70", "port": 1521},
    "fts-ftretail-prd": {"host": " fts-scan0-ve.farmatodo.com", "port": 1521},
    "fts-utility-prd": {"host": " fts-scan0-ve.farmatodo.com", "port": 1521},
    "fts-odi-prd": {"host": " fts-scan0-ve.farmatodo.com", "port": 1521},
    "ftd-staging-prd": {"host": " fts-scan0-ve.farmatodo.com", "port": 1521},
    "sim-prd": {"host": "sim-scan1-ve.farmatodo.com", "port": 1521},
    "sim-odi-prd": {"host": "sim-scan1-ve.farmatodo.com", "port": 1521},
    "xcenter-prd": {"host": "xoffice-scan0-ve.farmatodo.com", "port": 1521},
    "repquue-prd": {"host": "xoffice-scan0-ve.farmatodo.com", "port": 1521},
    "xadmin-prd": {"host": "xoffice-scan0-ve.farmatodo.com", "port": 1521},
    "bdos-prd": {"host": "dlvep026.farmatodo.com", "port": 1521},
    "bdos-rehub-ve-prd": {"host": "bdos-scan0.farmatodo.com", "port": 1521},
    "bdos-rehub-prd": {"host": "bdos-scan0.farmatodo.com", "port": 1521},
    "bdos-utility-prd": {"host": "bdos-scan0.farmatodo.com", "port": 1521},
    "bdos-odi-prd": {"host": "bdos-scan0.farmatodo.com", "port": 1521},
    "bdos-labeling-prd": {"host": "bdos-scan0.farmatodo.com", "port": 1521},
    "dely-bducd": {"host": "10.194.0.3", "port": 1521},
    "dely-bdos": {"host": "10.194.0.3", "port": 1521},
    "dely-bdom": {"host": "10.194.0.3", "port": 1521}
    
}


# CONFIGURACIÓN DE ENTORNO
LIB_ORACLE = "/u01/app/oracle/products/12.2.0/client_1/lib"
WALLET_DIR = "/oretail/webfts/wallet"

# 1. Definir TNS_ADMIN para que Oracle sepa dónde buscar el tnsnames.ora y sqlnet.ora
os.environ["TNS_ADMIN"] = WALLET_DIR

# 2. Inicializar el cliente (solo se hace una vez)
try:
    cx_Oracle.init_oracle_client(lib_dir=LIB_ORACLE)
except Exception as e:
    logging.error(f"Error inicializando Oracle Client: {e}")


# Configuración básica de logging (puedes mover esto a tu main)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def connection_db(dsn_alias, query, heading=None):
    """
    Ejecuta una consulta SQL usando Oracle Wallet.
    - dsn_alias: El nombre del servicio en tu tnsnames.ora (ej. "rwms-qa")
    """
    config = DB_CONFIG.get(dsn_alias)
    if not config:
        raise ValueError(f"El alias '{dsn_alias}' no está definido en la configuración.")
    
    host = config['host']
    port = config['port']
    
    connection = None
    cursor = None
    timeout = 10
    
    try:
        # 1. Validación de red (Fail fast)
        # Sigue siendo útil para verificar que el servidor de BD escucha
        with socket.create_connection((host, port), timeout=timeout):
            pass 
        
        # 2. Conexión a Base de Datos usando la Wallet
        # No pasamos usuario ni contraseña porque están en la Wallet
        connection = cx_Oracle.connect(dsn=dsn_alias)
        cursor = connection.cursor()
        
        logging.info(f"Ejecutando query en {dsn_alias} ({host}): {query[:50]}...")

        # 3. Ejecución
        cursor.execute(query)

        # 4. Detección Inteligente de Tipo de Query
        if cursor.description:
            head = [i[0] for i in cursor.description]
            rows = cursor.fetchall()
            
            # Reemplazar None por ""
            body_procesado = [
                tuple("" if celda is None else celda for celda in fila) 
                for fila in rows
            ]
            
            logging.info(f"Query SELECT exitosa. Filas: {len(body_procesado)}")
            
            if heading == "Y":
                return head, body_procesado
            else:
                return body_procesado
            
        else:
            rows_affected = cursor.rowcount
            connection.commit()
            logging.info(f"DML ejecutado. Filas afectadas: {rows_affected}")
            return None, rows_affected

    except socket.error as e:
        logging.error(f"Error de red/puerto en {host}:{port}: {e}")
        raise
    except cx_Oracle.DatabaseError as e:
        error, = e.args
        logging.error(f"Error de Oracle (ORA-{error.code}): {error.message}")
        raise
    except Exception as e:
        logging.error(f"Error inesperado: {e}")
        raise
    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if connection:
            try: connection.close()
            except: pass

def connection_db_procedure(dsn_alias, procedure, *args):
    """
    Ejecuta un SP de Oracle con argumentos totalmente dinámicos.
    
    Parámetros:
    - conexiones_bd: String de conexión.
    - host, port: Para validación de socket.
    - procedure: Nombre del SP.
    - *args: CUALQUIER cantidad de variables de entrada (0, 1, 9, 20...).
             Pueden ser JSON, strings, números, etc.
    - timeout: Opcional (por defecto 30).
    
    Comportamiento:
    1. Recibe todos los argumentos en *args.
    2. Agrega automáticamente un CURSOR de salida al final de la lista.
    3. Ejecuta el procedimiento.
    """
    config = DB_CONFIG.get(dsn_alias)
    if not config:
        raise ValueError(f"El alias '{dsn_alias}' no está definido en la configuración.")
    
    host = config['host']
    port = config['port']
    
    connection = None
    cursor = None
    timeout =10
    try:
        with socket.create_connection((host, port), timeout=timeout):
            connection = cx_Oracle.connect(dsn=dsn_alias)
            cursor = connection.cursor()
            
            # 1. Preparamos el cursor de salida (siempre va al final)
            out_cur = cursor.var(cx_Oracle.CURSOR)
            
            # 2. Procesamos los argumentos dinámicos
            parametros_procesados = []
            
            for arg in args:
                # Si envías un Diccionario o Lista, lo convertimos a texto JSON automáticamente
                # Esto es útil si tu SP espera un CLOB o VARCHAR con formato JSON
                if isinstance(arg, (dict, list)):
                    try:
                        parametros_procesados.append(json.dumps(arg, ensure_ascii=False))
                    except:
                        parametros_procesados.append(arg)
                else:
                    parametros_procesados.append(arg)
            
            # 3. Agregamos el cursor al final de la lista
            parametros_procesados.append(out_cur)
            
            # 4. Ejecutamos el procedimiento
            # * IMPORTANTE: Aquí cx_Oracle recibe la lista exacta de parámetros
            cursor.callproc(procedure, parametros_procesados)
            
            resul = []
            for fila in out_cur.getvalue():
                resul.append(list(fila))
            
            return resul

    except Exception as e:
        # Retorna el error exacto para que sepas qué pasó
        return f"Error ejecutando {procedure}: {str(e)}"

    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if connection:
            try: connection.close()
            except: pass
            
def connection_db_data(conexiones_bd, host, port, query,heading=None):
    """
    Ejecuta una consulta SQL (SELECT o DML) de forma segura.
    Retorna:
        - (headers, data) si es un SELECT.
        - (None, rowcount) si es un DML (INSERT/UPDATE/DELETE).
    """
    connection = None
    cursor = None
    timeout=10
    
    try:
        # 1. Validación de red (Fail fast)
        # Verificamos si el puerto responde antes de intentar conectar con el driver
        with socket.create_connection((host, port), timeout=timeout):
            pass 
        
        # 2. Conexión a Base de Datos
        connection = cx_Oracle.connect(conexiones_bd)
        cursor = connection.cursor()
        
        logging.info(f"Ejecutando query en {host}: {query[:50]}...") # Loguea solo el inicio para no ensuciar

        # 3. Ejecución
        cursor.execute(query)

        # 4. Detección Inteligente de Tipo de Query
        # Si cursor.description no es None, es una query que devuelve datos (SELECT)
        if cursor.description:
            # Obtener headers
            head = [i[0] for i in cursor.description]
            
            # Obtener datos y limpiar 'None' de forma eficiente
            rows = cursor.fetchall()
            
            # List comprehension optimizada para reemplazar None por ""
            body_procesado = [
                tuple("" if celda is None else celda for celda in fila) 
                for fila in rows
            ]
            
            logging.info(f"Query SELECT exitosa. Filas retornadas: {len(body_procesado)}")
            
            if heading=="Y":
                return head, body_procesado
            else:
                return body_procesado
            
        else:
            # Es un DML (INSERT, UPDATE, DELETE) o DDL
            rows_affected = cursor.rowcount
            connection.commit()
            logging.info(f"Sentencia DML ejecutada. Filas afectadas: {rows_affected}")
            return None, rows_affected

    except socket.timeout:
        logging.error(f"Timeout de red al conectar con {host}:{port} después de {timeout}s")
        raise # Re-lanzamos para que quien llame a la función decida qué hacer
    except cx_Oracle.DatabaseError as e:
        error, = e.args
        logging.error(f"Error de Oracle (Código {error.code}): {error.message}")
        raise
    except Exception as e:
        logging.error(f"Error inesperado: {e}")
        raise
    finally:
        # 5. Limpieza Segura de Recursos
        if cursor:
            try:
                cursor.close()
            except: pass
        if connection:
            try:
                connection.close()
            except: pass

def connection_db_procedure_data(conexiones_bd, host, port, procedure, *args):
    """
    Ejecuta un SP de Oracle con argumentos totalmente dinámicos.
    
    Parámetros:
    - conexiones_bd: String de conexión.
    - host, port: Para validación de socket.
    - procedure: Nombre del SP.
    - *args: CUALQUIER cantidad de variables de entrada (0, 1, 9, 20...).
             Pueden ser JSON, strings, números, etc.
    - timeout: Opcional (por defecto 30).
    
    Comportamiento:
    1. Recibe todos los argumentos en *args.
    2. Agrega automáticamente un CURSOR de salida al final de la lista.
    3. Ejecuta el procedimiento.
    """
    connection = None
    cursor = None
    timeout =10
    try:
        with socket.create_connection((host, port), timeout=timeout):
            connection = cx_Oracle.connect(conexiones_bd)
            cursor = connection.cursor()
            
            # 1. Preparamos el cursor de salida (siempre va al final)
            out_cur = cursor.var(cx_Oracle.CURSOR)
            
            # 2. Procesamos los argumentos dinámicos
            parametros_procesados = []
            
            for arg in args:
                # Si envías un Diccionario o Lista, lo convertimos a texto JSON automáticamente
                # Esto es útil si tu SP espera un CLOB o VARCHAR con formato JSON
                if isinstance(arg, (dict, list)):
                    try:
                        parametros_procesados.append(json.dumps(arg, ensure_ascii=False))
                    except:
                        parametros_procesados.append(arg)
                else:
                    parametros_procesados.append(arg)
            
            # 3. Agregamos el cursor al final de la lista
            parametros_procesados.append(out_cur)
            
            # 4. Ejecutamos el procedimiento
            # * IMPORTANTE: Aquí cx_Oracle recibe la lista exacta de parámetros
            cursor.callproc(procedure, parametros_procesados)
            
            resul = []
            for fila in out_cur.getvalue():
                resul.append(list(fila))
            
            return resul

    except Exception as e:
        # Retorna el error exacto para que sepas qué pasó
        return f"Error ejecutando {procedure}: {str(e)}"

    finally:
        if cursor:
            try: cursor.close()
            except: pass
        if connection:
            try: connection.close()
            except: pass
            
def send_email(mascara, destinatarios, asunto, cuerpo_html, adjuntos=None, copias=None):
    """
    Envía correos flexibles.
    
    Parámetros:
    - destinatarios: str (separado por comas) o list.
    - asunto: str.
    - cuerpo_html: str (Código HTML del mensaje).
    - adjuntos: (Opcional) str (ruta archivo) o list (lista de rutas).
    - copias: (Opcional) str o list de correos en CC.
    """
    
    # Configuración del Servidor (Fijos según tu ejemplo)
    mail_server = "maill3.farmatodo.com"
    mail_port = 25
    email_sender = mascara

    # 1. Normalización de entradas (convierte strings a listas si es necesario)
    if isinstance(destinatarios, str):
        lista_destinatarios = [d.strip() for d in destinatarios.split(",")]
    else:
        lista_destinatarios = destinatarios

    if isinstance(copias, str):
        lista_copias = [c.strip() for c in copias.split(",")]
    elif copias is None:
        lista_copias = []
    else:
        lista_copias = copias

    if isinstance(adjuntos, str):
        lista_adjuntos = [adjuntos]
    elif adjuntos is None:
        lista_adjuntos = []
    else:
        lista_adjuntos = adjuntos

    # 2. Construcción del Objeto Email
    msg = MIMEMultipart()
    msg['From'] = email_sender
    msg['To'] = ", ".join(lista_destinatarios)
    msg['Subject'] = asunto
    
    if lista_copias:
        msg['Cc'] = ", ".join(lista_copias)

    msg.attach(MIMEText(cuerpo_html, "html"))

    # 3. Procesamiento de Adjuntos (Solo si existen)
    for ruta_archivo in lista_adjuntos:
        if os.path.isfile(ruta_archivo):
            try:
                with open(ruta_archivo, "rb") as attachment:
                    part = MIMEBase("application", "octet-stream")
                    part.set_payload(attachment.read())
                
                encoders.encode_base64(part)
                part.add_header(
                    "Content-Disposition",
                    f"attachment; filename= {os.path.basename(ruta_archivo)}",
                )
                msg.attach(part)
                print(f"Adjuntado: {os.path.basename(ruta_archivo)}")
            except Exception as e:
                print(f"Error adjuntando {ruta_archivo}: {e}")
        else:
            print(f"Advertencia: El archivo {ruta_archivo} no existe y no se adjuntará.")

    # 4. Envío del Correo
    # SMTP envia a la suma de TO + CC en el 'envelope', pero los headers definen quien ve que.
    todos_los_receptores = lista_destinatarios + lista_copias
    
    try:
        with smtplib.SMTP(mail_server, mail_port) as server:
            server.sendmail(email_sender, todos_los_receptores, msg.as_string())
        print("Correo enviado exitosamente.")
    except Exception as e:
        print(f"Fallo al enviar el correo: {e}")


def crear_en_excel(nombre_archivo, nombre_hoja,head, body):
  """
  Escribe datos en una hoja de Excel usando openpyxl.

  Args:
    nombre_archivo (str): El nombre del archivo de Excel (e.g., 'datos.xlsx').
    nombre_hoja (str): El nombre de la hoja donde se escribirán los datos.
    datos (list of lists): Los datos a escribir, donde cada lista interna
                           es una fila.
  """
  try:
    # Intenta cargar el libro de trabajo existente.
    # Si no existe, crea uno nuevo.
    try:
      libro = openpyxl.load_workbook(nombre_archivo)
    except FileNotFoundError:
      libro = openpyxl.Workbook()
      libro.save(nombre_archivo)  # Guarda el nuevo libro para poder trabajar con él.
      libro = openpyxl.load_workbook(nombre_archivo) # Recarga el libro
    
    if "Sheet" in libro.sheetnames:
        hoja_por_defecto = libro["Sheet"]
        libro.remove(hoja_por_defecto)
    # Si la hoja ya existe, la selecciona; si no, la crea.
    if nombre_hoja in libro.sheetnames:
      hoja = libro[nombre_hoja]
    else:
      hoja = libro.create_sheet(nombre_hoja)
    
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    border_style = Side(border_style="thin", color="CCCCCC")
    cell_border = Border(left=border_style, right=border_style, top=border_style, bottom=border_style)

    hoja.append(head)
    for cell in hoja[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = cell_border 

    # Escribe los datos fila por fila
    for fila_datos in body:
      hoja.append(fila_datos)

    # Guarda los cambios en el archivo
    libro.save(nombre_archivo)
    print(f"Datos escritos exitosamente en la hoja '{nombre_hoja}' del archivo '{nombre_archivo}'.")

  except Exception as e:
    print(f"Ocurrió un error: {e}")


def format_value(val):
    if val is None:
        return "NULL"

    elif isinstance(val, str):
        clean_str = val.replace("'", "''")
        return f"'{clean_str}'"

    elif isinstance(val, datetime):
        return f"TO_DATE('{val.strftime('%Y-%m-%d %H:%M:%S')}', 'YYYY-MM-DD HH24:MI:SS')"

    elif isinstance(val, date):
        return f"TO_DATE('{val.strftime('%Y-%m-%d')}', 'YYYY-MM-DD')"

    else:
        return str(val)

def create_sql(ruta_archivo, table_name, columns, datos):   
    row_count = 0
    col_names_str = ", ".join(columns)
    with open(ruta_archivo, "w", encoding="utf-8") as f:

        for row in datos:

            values = [format_value(val) for val in row]  
            values_str = ", ".join(values)

            insert_stmt = (
                f"INSERT INTO {table_name} ({col_names_str}) "
                f"VALUES ({values_str});\n"
            )

            f.write(insert_stmt)
            row_count += 1

        f.write("\nCOMMIT;\n")

    print(f"¡Éxito! Se generaron {row_count} sentencias INSERT en '{ruta_archivo}'.")

def run_bot_automic(nombre_objeto="WF.FTS.RUN_SCRIPTS_BOT"):
    """
    Ejecuta de forma fija el proceso WF.FTS.RUN_SCRIPTS_BOT en Automic
    con la contraseña oculta en el código.
    """
    # El usuario se mantiene visible
    usuario = "LARA.BOT/FARMATODO"
    
    password_oculta = "ZnRkMTIzNDU=" 
    password = base64.b64decode(password_oculta).decode('utf-8')
    
    # URL del endpoint
    url = "http://alved371.farmatodo.com:8088/ae/api/v1/0400/executions"
    
    headers = {
        "Content-Type": "application/json"
    }
    
    # Cadena fija según lo solicitado
    payload = {
        "object_name": nombre_objeto
    }
    
    # Desactivar advertencias de SSL (equivalente a -k de curl)
    requests.packages.urllib3.disable_warnings(requests.packages.urllib3.exceptions.InsecureRequestWarning)

    try:
        respuesta = requests.post(
            url, 
            auth=(usuario, password), 
            headers=headers, 
            json=payload, 
            verify=False
        )
        
        if respuesta.status_code in (200, 201):
            print(f"¡Ejecución exitosa! RunID: {respuesta.json().get('run_id')}")
            return respuesta.json()
        else:
            print(f" Error en la solicitud. Código: {respuesta.status_code}")
            print(f"Detalle: {respuesta.text}")
            return None
            
    except Exception as e:
        print(f"️ Ocurrió un error al intentar conectar: {e}")
        return None