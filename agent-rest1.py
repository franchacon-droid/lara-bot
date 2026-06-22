import os
import json
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage, AIMessage
from tools.Modificar_depa import modificar_pedido
from tools.consulta_promocion import consulta_promocion
from tools.migracion_ppv_a_ppv import validar_datos_migracion, confirmar_migracion
from tools.Eliminar_calendarios import eliminar_calendarios, previsualizar_eliminacion
from tools.cargar_uda import cargar_uda
from tools.conciliacion import solicitar_conciliacion_inventario
from tools.obtener_plantilla import obtener_plantilla
from tools.consulta_precio import consulta_precio

load_dotenv()

llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)

# 2. Lista de herramientas
tools_map = {
    "modificar_pedido": modificar_pedido,
    "eliminar_calendarios": eliminar_calendarios,
    "previsualizar_eliminacion": previsualizar_eliminacion,
    "cargar_uda": cargar_uda,
    "consulta_precio": consulta_precio,
    "consulta_promocion": consulta_promocion,
    "obtener_plantilla": obtener_plantilla,
    "validar_datos_migracion": validar_datos_migracion,
    "confirmar_migracion": confirmar_migracion,
    "solicitar_conciliacion_inventario": solicitar_conciliacion_inventario
}

# 3. Vincular herramientas
llm_with_tools = llm.bind_tools(list(tools_map.values()))

system_prompt = """
Eres un asistente experto en gestión de pedidos (RMS).
- Si el usuario envía texto simple, responde amablemente.
- Respondes preguntas relacionadas a las herramientas si son de otro tipo no responde.
- Si el usuario menciona una RUTA DE ARCHIVO (ej: uploads/archivo.xlsx), lee el encabezado y segun el encabezado elegige que herramienta utilizar.
- Si el usuario pide una plantilla o formato, usa 'obtener_plantilla'.
Responde siempre indicando el nombre del user, presonalizando el trato.

REGLA CRÍTICA SOBRE RESPUESTAS DE HERRAMIENTAS:
Cuando una herramienta devuelva un resumen (ej: cantidad de líneas cargadas,
filas insertadas, estado del proceso), debes mostrar ese resumen COMPLETO al
usuario sin omitir detalles. No lo resumas ni lo reformules quitando datos.

REGLAS PARA MIGRACIÓN DE PROVEEDORES:
1. Si el usuario pide migrar ítems de un proveedor a otro, DEBES llamar primero a 'validar_datos_migracion'.
2. Presenta el resumen de validación al usuario de forma clara.
3. BAJO NINGUNA CIRCUNSTANCIA ejecutes la migración sin que el usuario confirme explícitamente (ej: "Sí", "Procede", "Dale").
4. Una vez recibida la confirmación, llama a 'ejecutar_migracion_items' usando los mismos datos validados.

El ususario puede solicitar conciliacion de inventario.

Simpre al finalizar algun proceso responde Estoy para servirte, algo mas en lo que te pueda ayudar?
"""

# --- Inicializar el historial FUERA de la función ---
chat_history = [
    SystemMessage(content=system_prompt)
]


def procesar_mensaje(mensaje_usuario: str) -> str:
    try:
        # Agregar el mensaje del usuario al historial existente
        chat_history.append(HumanMessage(content=mensaje_usuario))

        # 1. Invocación al modelo pasando TODO el historial
        ai_msg = llm_with_tools.invoke(chat_history)

        # Guardar la respuesta de la IA
        chat_history.append(ai_msg)

        # 2. Verificar si el modelo quiere usar herramientas
        if ai_msg.tool_calls:
            tool_call = ai_msg.tool_calls[0]
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            tool_call_id = tool_call["id"]

            print(f"--- Agente decidió usar herramienta: {tool_name} con args: {tool_args}")

            if tool_name in tools_map:
                selected_tool = tools_map[tool_name]

                tool_output = selected_tool.invoke(tool_args)

                tool_msg = ToolMessage(
                    tool_call_id=tool_call_id,
                    content=str(tool_output),
                    name=tool_name
                )
                chat_history.append(tool_msg)

                # Caso 1: la tool devuelve un archivo para descargar
                if isinstance(tool_output, dict) and tool_output.get("download_file"):
                    return tool_output

                # Caso 2: la tool tiene return_direct=True
                # Devolvemos el output TAL CUAL para que el usuario vea el
                # resumen completo (líneas insertadas, aviso de correo, etc.)
                # Igual guardamos un AIMessage en el historial para no perder
                # el contexto en los siguientes turnos.
                if getattr(selected_tool, "return_direct", False):
                    respuesta_directa = (
                        f"{tool_output}\n\n"
                        "Estoy para servirte, ¿algo más en lo que te pueda ayudar?"
                    )
                    chat_history.append(AIMessage(content=respuesta_directa))
                    return respuesta_directa

                # Caso 3: tool normal -> dejamos que el LLM redacte la respuesta final
                final_response = llm_with_tools.invoke(chat_history)
                chat_history.append(final_response)

                return final_response.content
            else:
                return f"Error: Herramienta desconocida {tool_name}"

        # 3. Si no hubo herramientas, devolver el contenido normal
        return ai_msg.content

    except Exception as e:
        return f"Error procesando mensaje: {str(e)}"