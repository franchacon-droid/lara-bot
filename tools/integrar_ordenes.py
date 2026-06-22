import json
from datetime import datetime
from typing import List
from langchain.tools import tool
from pydantic.v1 import BaseModel, Field
from functions.funtions import connection_db, connection_db_procedure, run_bot_automic


class IntegrarInput(BaseModel):
    valores: List[str] = Field(
        description="Lista de tiendas o distros (PUSH_NO) a integrar (ej. ['55228'] o ['1234','1235'])."
    )
    tipo: str = Field(
        default="distro",
        description="Criterio de integración: 'tienda' o 'distro'."
    )


@tool("previsualizar_integracion", args_schema=IntegrarInput)
def previsualizar_integracion(valores: List[str], tipo: str = "distro") -> str:
    """
    Muestra las órdenes que quedarán en estatus 'L' para integrar por tienda o por distro.
    Úsala SIEMPRE antes de ejecutar la integración.
    """
    vals = ", ".join(f"'{v.strip()}'" for v in valores)

    if tipo == "distro":
        sql = f"""
            SELECT OH.STORE, OH.ORDER_NO, PO.PUSH_NO, OH.STATUS
            FROM REHUB.PUSH_ORDERS PO
                 INNER JOIN REHUB.ORDER_HEAD OH ON (PO.ORDER_NO = OH.ORDER_NO)
            WHERE PO.PUSH_NO IN ({vals})
            ORDER BY OH.ORDER_NO
        """
    else:  # tienda
        sql = f"""
            SELECT OH.STORE, OH.ORDER_NO, NULL AS PUSH_NO, OH.STATUS
            FROM REHUB.ORDER_HEAD OH
            WHERE OH.COUNTRY = 'VE'
              AND OH.STORE IN ({vals})
              AND TRUNC(OH.CREATE_DATE) = TRUNC(SYSDATE)
              AND OH.SUPPLIER IN (2901, 2911)
              AND OH.ORDER_TYPE NOT IN ('PEA')
              AND OH.STATUS = 'L'
            ORDER BY OH.ORDER_NO
        """

    try:
        head, body = connection_db("bdos-rehub-qa", sql, heading="Y")
        if not body:
            return f"No se encontraron órdenes para {tipo}(s) {valores}."

        resumen = f"**Órdenes a integrar por {tipo} ({valores}):**\n\n"
        for fila in body:
            resumen += (
                f"▪️ Orden {fila[1]} | Tienda {fila[0]} | "
                f"Distro {fila[2]} | Estado {fila[3]}\n"
            )
        resumen += "-----------------------------------------\n"
        return (
            f"{resumen}\n"
            f"IMPORTANTE PARA EL ASISTENTE: Dile al usuario: "
            f"'He encontrado estas órdenes. ¿Confirmas la integración? Responde SI para proceder'."
        )
    except Exception as e:
        return f"Error al consultar la base de datos: {str(e)}"


@tool("ejecutar_integracion", args_schema=IntegrarInput)
def ejecutar_integracion(valores: List[str], tipo: str = "distro") -> str:
    """
    Registra la integración (por tienda o distro) en la tabla de control y dispara el bot de Automic.
    Úsala SOLO DESPUÉS de que el usuario confirme explícitamente.
    """
    print(f"--- Ejecutando integración por {tipo}: {valores} ---")

    datos = {
        "tipo": tipo,
        "valores": [str(v).strip() for v in valores]
    }
    json_para_bd = json.dumps(datos)

    try:
        connection_db_procedure(
            "bdos-utility-qa",
            "UTILITY.SP_INSERT_PYTHON_CONTROL",
            "integrate_order.py",
            json_para_bd,
            datetime.now()
        )

        run_bot_automic()

        procesados = ", ".join(valores)
        return (
            f"✅ La integración por {tipo} ({procesados}) ha sido registrada. "
            f"Una vez se ejecute el proceso ODI.JOBS.TRANSFERS se notificará por correo."
        )
    except Exception as e:
        return f"❌ Error al registrar la integración: {str(e)}"