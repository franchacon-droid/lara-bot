from langchain.tools import tool
from pydantic.v1 import BaseModel, Field
from typing import Optional

class PlantillaInput(BaseModel):
    # Hacemos el campo opcional y mejoramos la descripción para el Agente
    tipo_plantilla: Optional[str] = Field(
        None, 
        description="El nombre de la plantilla específica a descargar (ej. 'uda', 'pedidos'). Si el usuario pregunta qué plantillas hay disponibles o no especifica una, dejar este campo vacío."
    )

@tool("obtener_plantilla", args_schema=PlantillaInput)
def obtener_plantilla(tipo_plantilla: Optional[str] = None):
    """
    Utiliza esta herramienta cuando el usuario pregunte por las plantillas disponibles 
    o cuando solicite descargar una plantilla específica como 'uda' o 'pedidos'.
    """
    
    # Diccionario maestro de plantillas
    plantillas = {
        "uda": "CARGA_UDA.xlsx",
        "pedidos": "MODIFICAR_DEPA.xlsx"
    }

    # CASO 1: El usuario pregunta qué plantillas hay disponibles (tipo_plantilla es None o vacío)
    if not tipo_plantilla or tipo_plantilla.strip() == "":
        lista_disponible = ", ".join(plantillas.keys())
        return {
            "mensaje": f"Las plantillas disponibles que puedes solicitar son: {lista_disponible}."
        }

    # CASO 2: El usuario solicitó una plantilla específica
    nombre_archivo = plantillas.get(tipo_plantilla.lower().strip())

    if not nombre_archivo:
        lista_disponible = ", ".join(plantillas.keys())
        return {
            "mensaje": f"La plantilla '{tipo_plantilla}' no existe. Las opciones disponibles son: {lista_disponible}."
        }

    return {
        "mensaje": f"Plantilla '{tipo_plantilla}' encontrada exitosamente.",
        "download_file": nombre_archivo
    }