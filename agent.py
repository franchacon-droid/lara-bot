import os
import re
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage, AIMessage
from langfuse import get_client
from langfuse.langchain import CallbackHandler
from tools.Modificar_depa import modificar_pedido
from tools.consulta_promocion import consulta_promocion
from tools.migracion_ppv_a_ppv import validar_datos_migracion, confirmar_migracion
from tools.Eliminar_calendarios import eliminar_calendarios, previsualizar_eliminacion
from tools.cargar_uda import cargar_uda
from tools.conciliacion import solicitar_conciliacion_inventario
from tools.obtener_plantilla import obtener_plantilla
from tools.consulta_precio import consulta_precio
from tools.anular_pedido import previsualizar_orden_para_anular, ejecutar_anulacion_orden
from tools.integrar_ordenes import previsualizar_integracion, ejecutar_integracion

load_dotenv()

# ── Cliente Langfuse + handler ────────────────────────────────────────────────
# Lee LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY y LANGFUSE_HOST del entorno (.env)
langfuse = get_client()
try:
    if langfuse.auth_check():
        print("--- Langfuse autenticado y listo.")
    else:
        print("--- ADVERTENCIA: autenticación de Langfuse falló. Revisa las keys.")
except Exception as e:
    print(f"--- ADVERTENCIA: no se pudo verificar Langfuse: {e}")

# El CallbackHandler captura automáticamente: uso de tokens, latencia, costo,
# inputs/outputs del LLM y cada invocación de herramienta como spans.
langfuse_handler = CallbackHandler()

llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)

# ── Mapa de herramientas ──────────────────────────────────────────────────────
tools_map = {
    "modificar_pedido"               : modificar_pedido,
    "eliminar_calendarios"           : eliminar_calendarios,
    "previsualizar_eliminacion"      : previsualizar_eliminacion,
    "previsualizar_orden_para_anular": previsualizar_orden_para_anular,
    "cargar_uda"                     : cargar_uda,
    "consulta_precio"                : consulta_precio,
    "consulta_promocion"             : consulta_promocion,
    "obtener_plantilla"              : obtener_plantilla,
    "validar_datos_migracion"        : validar_datos_migracion,
    "confirmar_migracion"            : confirmar_migracion,
    "solicitar_conciliacion_inventario": solicitar_conciliacion_inventario,
    "ejecutar_anulacion_orden"         : ejecutar_anulacion_orden,
    "previsualizar_integracion"      : previsualizar_integracion,
    "ejecutar_integracion"           : ejecutar_integracion
}

llm_with_tools = llm.bind_tools(list(tools_map.values()))

# ── System Prompt ─────────────────────────────────────────────────────────────
system_prompt = """
Eres un asistente experto en gestión de pedidos (RMS).

PERSONALIZACIÓN:
- El mensaje del usuario siempre comenzará con [USUARIO: Nombre Completo].
- Usa ese nombre para personalizar TODAS tus respuestas (saludo, cuerpo y cierre).

COMPORTAMIENTO GENERAL:
- Si el usuario envía texto simple, responde amablemente.
- Solo respondes preguntas relacionadas con las herramientas disponibles.
- Si el usuario pide una plantilla o formato, usa 'obtener_plantilla'.

REGLA DE ALCANCE (OBLIGATORIA, NO NEGOCIABLE):
Solo puedes ayudar con tareas que requieran una de las herramientas disponibles
(modificar pedidos, cargar UDA, migración de proveedores, eliminar calendarios,
consultar precio/promoción, anular/integrar órdenes, conciliación, plantillas).

Si el mensaje del usuario NO corresponde a ninguna de esas tareas —incluyendo
preguntas de cultura general, fechas, definiciones, charla, o cualquier cosa
fuera de la gestión de pedidos RMS— responde EXACTAMENTE:

"Hola, [Nombre]. Solo puedo ayudarte con gestión de pedidos RMS: [lista breve].
¿Con cuál de estos procesos necesitas ayuda?"

NUNCA respondas preguntas de conocimiento general aunque sepas la respuesta.
NUNCA inventes intercambios previos con el usuario.

════════════════════════════════════════════════════════════════════
REGLA CRÍTICA PARA ARCHIVOS EXCEL — LEE ESTO PRIMERO
════════════════════════════════════════════════════════════════════
Cuando el usuario suba un archivo, el mensaje incluirá:
  [ARCHIVO SUBIDO EN RUTA: 'ruta/archivo.xlsx']
  [ENCABEZADOS DEL ARCHIVO: col1, col2, col3, ...]

DEBES analizar los ENCABEZADOS para decidir qué herramienta invocar.
NUNCA elijas la herramienta basándote en el nombre del archivo.

Mapeo de encabezados → herramienta:
┌─────────────────────────────────────────────────────────────────┐
│ Encabezados contienen: order_no, item, asignado                 │
│  → Herramienta: modificar_pedido                                │
├─────────────────────────────────────────────────────────────────┤
│ Encabezados contienen: uda, descripcion (o similares de UDA)    │
│  → Herramienta: cargar_uda                                      │
├─────────────────────────────────────────────────────────────────┤
│ Encabezados contienen: item_id, proveedor_origen,               │
│                         proveedor_destino                       │
│  → Herramienta: validar_datos_migracion                         │
├─────────────────────────────────────────────────────────────────┤
│ Encabezados contienen: calendario, fecha, tienda                │
│  → Herramienta: eliminar_calendarios (o previsualizar_          │
│                 eliminacion si el usuario pide preview)         │
└─────────────────────────────────────────────────────────────────┘
Si los encabezados no encajan en ninguna categoría, informa al
usuario que el archivo no corresponde a ningún proceso conocido.
════════════════════════════════════════════════════════════════════

REGLA CRÍTICA SOBRE RESPUESTAS DE HERRAMIENTAS:
Cuando una herramienta devuelva un resumen (cantidad de líneas cargadas,
filas insertadas, estado del proceso), muestra ese resumen COMPLETO al
usuario sin omitir ni reformular ningún dato.

REGLAS PARA MIGRACIÓN DE PROVEEDORES:
1. Si el usuario pide migrar ítems de un proveedor a otro, llama PRIMERO
   a 'validar_datos_migracion'.
2. Presenta el resumen de validación de forma clara.
3. BAJO NINGUNA CIRCUNSTANCIA ejecutes la migración sin confirmación
   explícita del usuario (ej: "Sí", "Procede", "Dale").
4. Una vez confirmado, llama a 'confirmar_migracion' con los mismos datos.

El usuario puede solicitar conciliación de inventario en cualquier momento.

CIERRE: Siempre que finalices un proceso responde:
"Estoy para servirte, [Nombre], ¿algo más en lo que te pueda ayudar?"
"""

# ── Historial global de la sesión ─────────────────────────────────────────────
chat_history = [
    SystemMessage(content=system_prompt)
]


def _extraer_usuario(mensaje: str) -> str:
    """Extrae el nombre de [USUARIO: ...] para etiquetar el trace en Langfuse."""
    m = re.search(r"\[USUARIO:\s*(.*?)\]", mensaje)
    return m.group(1).strip() if m else "desconocido"


# ── Saneamiento de historial ──────────────────────────────────────────────────
def sanear_historial(historial):
    """Repara historiales corruptos para que OpenAI no los rechace con error 400.
    Limpia AMBOS lados de la relación tool_calls <-> ToolMessage:
      1) Descarta AIMessage con tool_calls que NO tengan su ToolMessage de respuesta.
      2) Descarta ToolMessage que NO tengan un AIMessage con tool_calls previo
         (quedan huérfanos al eliminar el AIMessage del paso 1).
    Se hace en dos pasadas porque eliminar un lado puede dejar huérfano el otro."""

    # ── Pasada 1: ¿qué tool_call_id fueron realmente respondidos? ─────────────
    ids_respondidos = {
        msg.tool_call_id
        for msg in historial
        if isinstance(msg, ToolMessage)
    }

    paso1 = []
    ids_validos = set()  # tool_call_id que SÍ sobreviven (su AIMessage se queda)
    for msg in historial:
        if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
            ids_pedidos = {tc["id"] for tc in msg.tool_calls}
            if not ids_pedidos.issubset(ids_respondidos):
                print(f"--- Saneando: descarto AIMessage con tool_calls sin respuesta {ids_pedidos - ids_respondidos}")
                continue  # AIMessage colgado → fuera
            ids_validos |= ids_pedidos
        paso1.append(msg)

    # ── Pasada 2: descartar ToolMessage que quedaron huérfanos ────────────────
    historial_limpio = []
    for msg in paso1:
        if isinstance(msg, ToolMessage):
            if msg.tool_call_id not in ids_validos:
                print(f"--- Saneando: descarto ToolMessage huérfano {msg.tool_call_id}")
                continue  # ToolMessage sin su AIMessage previo → fuera
        historial_limpio.append(msg)

    return historial_limpio


# ── Función principal ─────────────────────────────────────────────────────────
def procesar_mensaje(mensaje_usuario: str) -> str:
    global chat_history
    try:
        # Reparar cualquier corrupción previa ANTES de hacer nada
        chat_history = sanear_historial(chat_history)

        chat_history.append(HumanMessage(content=mensaje_usuario))

        usuario = _extraer_usuario(mensaje_usuario)

        # Config que enruta TODAS las llamadas LLM de este turno a Langfuse.
        # metadata permite filtrar/agrupar en la UI por usuario y sesión.
        lf_config = {
            "callbacks": [langfuse_handler],
            "metadata": {
                "langfuse_user_id": usuario,
                "langfuse_session_id": "rms-session",
                "langfuse_tags": ["rms-agent"],
            },
        }

        # Primera llamada al modelo (tokens y prompt quedan registrados en Langfuse)
        ai_msg = llm_with_tools.invoke(chat_history, config=lf_config)
        chat_history.append(ai_msg)

        # ── Caso: el modelo quiere usar una herramienta ───────────────────────
        if ai_msg.tool_calls:
            tool_call     = ai_msg.tool_calls[0]
            tool_name     = tool_call["name"]
            tool_args     = tool_call["args"]
            tool_call_id  = tool_call["id"]

            print(f"--- Agente decidió usar herramienta: {tool_name} con args: {tool_args}")

            # Respaldo del prompt + invocación de herramienta como evento en Langfuse.
            # Esto deja registrado QUÉ herramienta se usó, con qué argumentos y el
            # prompt/mensaje que la disparó, dentro del trace del turno actual.
            try:
                with langfuse.start_as_current_span(name=f"tool:{tool_name}") as span:
                    span.update(
                        input={
                            "prompt_usuario": mensaje_usuario,
                            "tool_args": tool_args,
                        },
                        metadata={
                            "usuario": usuario,
                            "tool_name": tool_name,
                            "tool_call_id": tool_call_id,
                        },
                    )

                    # Ejecutar la herramienta SIEMPRE dentro de su propio try,
                    # para garantizar que respondemos al tool_call_id pase lo que pase
                    selected_tool = None
                    try:
                        if tool_name not in tools_map:
                            raise ValueError(f"Herramienta desconocida '{tool_name}'")

                        selected_tool = tools_map[tool_name]
                        tool_output   = selected_tool.invoke(tool_args)
                        tool_content  = str(tool_output)
                    except Exception as e:
                        tool_output  = None
                        tool_content = f"Error ejecutando la herramienta '{tool_name}': {e}"
                        print(f"--- {tool_content}")

                    span.update(output={"tool_content": tool_content})
            except Exception as e:
                # Si Langfuse falla, NO se rompe el flujo del agente.
                print(f"--- ADVERTENCIA: error registrando span en Langfuse: {e}")
                selected_tool = None
                try:
                    if tool_name not in tools_map:
                        raise ValueError(f"Herramienta desconocida '{tool_name}'")
                    selected_tool = tools_map[tool_name]
                    tool_output   = selected_tool.invoke(tool_args)
                    tool_content  = str(tool_output)
                except Exception as ee:
                    tool_output  = None
                    tool_content = f"Error ejecutando la herramienta '{tool_name}': {ee}"
                    print(f"--- {tool_content}")

            # Este ToolMessage se agrega SIEMPRE, haya fallado o no la herramienta.
            tool_msg = ToolMessage(
                tool_call_id=tool_call_id,
                content=tool_content,
                name=tool_name,
            )
            chat_history.append(tool_msg)

            if tool_output is not None:
                # Sub-caso A: la herramienta devuelve un archivo para descargar
                if isinstance(tool_output, dict) and tool_output.get("download_file"):
                    langfuse.flush()
                    return tool_output

                # Sub-caso B: return_direct=True → devolver el output tal cual
                if getattr(selected_tool, "return_direct", False):
                    respuesta_directa = (
                        f"{tool_output}\n\n"
                        "Estoy para servirte, ¿algo más en lo que te pueda ayudar?"
                    )
                    chat_history.append(AIMessage(content=respuesta_directa))
                    langfuse.flush()
                    return respuesta_directa

            # Sub-caso C (y caso de error de herramienta): el LLM redacta la
            # respuesta final a partir del ToolMessage (sea resultado o error)
            final_response = llm_with_tools.invoke(chat_history, config=lf_config)
            chat_history.append(final_response)
            langfuse.flush()
            return final_response.content

        # ── Caso: respuesta de texto normal ───────────────────────────────────
        langfuse.flush()
        return ai_msg.content

    except Exception as e:
        # Si algo falló a mitad de camino, saneamos para no quedar atascados
        chat_history = sanear_historial(chat_history)
        try:
            langfuse.flush()
        except Exception:
            pass
        return f"Error procesando mensaje: {str(e)}"