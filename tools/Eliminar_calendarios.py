from typing import Optional, List
from datetime import datetime
from langchain.tools import tool
from pydantic.v1 import BaseModel, Field
from functions.funtions import connection_db, send_email, create_sql

# =============================================
# CONFIGURACION
# =============================================
TABLE_NAME  = "rehub.automatic_order_schedule_cycle"
DB_NAME     = "bdos-qa"                                          # ajusta a tu ambiente
BACKUP_DIR  = "/tmp"                                             # carpeta del .sql
MAIL_SENDER = "rehub@farmatodo.com"                              # remitente
DEFAULT_TO  = ["fran.chacon@farmatodo.com"]  # destinatarios default

# =============================================
# DIAS DE LA SEMANA (Domingo = 1)
# =============================================
DAY_MAP = {
    "domingo": 1, "dom": 1,
    "lunes": 2, "lun": 2,
    "martes": 3, "mar": 3,
    "miercoles": 4, "miércoles": 4, "mie": 4, "mié": 4,
    "jueves": 5, "jue": 5,
    "viernes": 6, "vie": 6,
    "sabado": 7, "sábado": 7, "sab": 7, "sáb": 7,
}
DAY_NAMES = {1: "Domingo", 2: "Lunes", 3: "Martes", 4: "Miércoles",
             5: "Jueves", 6: "Viernes", 7: "Sábado"}


# =============================================
# MODELOS PYDANTIC
# =============================================
class DeleteCalendarInput(BaseModel):
    supplier_id: Optional[int] = Field(
        default=None,
        description=(
            "ID numerico del proveedor. None = TODOS los proveedores. "
            "Si es None, OBLIGATORIO pasar una lista de `stores` "
            "(no se permite borrar la tabla completa)."
        )
    )
    stores: Optional[List[int]] = Field(
        default=None,
        description=(
            "Lista de IDs de tiendas (numericos). None = todas las tiendas. "
            "OBLIGATORIO si supplier_id es None."
        )
    )
    order_days: Optional[list] = Field(
        default=None,
        description=(
            "Lista de dias. PREFIERE pasar nombres en español: "
            "'lunes','martes','miercoles','jueves','viernes','sabado','domingo'. "
            "Tambien acepta numeros con esquema ORACLE: Domingo=1, Lunes=2, "
            "Martes=3, Miercoles=4, Jueves=5, Viernes=6, Sabado=7. "
            "OJO: NO uses esquema ISO (Lunes=1). None = todos los dias."
        )
    )
    dry_run: bool = Field(
        default=True,
        description="True = simula. False = ejecuta DELETE + envia correo."
    )
    destinatarios: Optional[List[str]] = Field(
        default=None,
        description="Correos a notificar. None = usa DEFAULT_TO."
    )


class PreviewSQLInput(BaseModel):
    supplier_id: Optional[int] = Field(
        default=None,
        description=(
            "ID del proveedor. None = todos los proveedores "
            "(requiere stores para evitar barrer la tabla)."
        )
    )
    stores: Optional[List[int]] = Field(default=None)
    order_days: Optional[list] = Field(
        default=None,
        description=(
            "Lista de dias. Nombres en español o numeros esquema ORACLE "
            "(Domingo=1, Lunes=2, Martes=3, Miercoles=4, Jueves=5, "
            "Viernes=6, Sabado=7). NO uses esquema ISO."
        )
    )


# =============================================
# VALIDACION DE FILTROS (seguridad)
# =============================================
def _validate_filters(supplier_id, stores):
    """
    Regla de seguridad: debe haber al menos un supplier_id o una lista de
    stores. Filtrar solo por dia (sin proveedor ni tienda) afectaria
    toda la tabla y queda bloqueado.
    """
    if not supplier_id and not stores:
        raise ValueError(
            "Filtro insuficiente: debes indicar al menos un supplier_id "
            "o una lista de stores. No se permite eliminar solo por "
            "order_days (afectaria toda la tabla)."
        )


# =============================================
# HELPERS DE SQL
# =============================================
def _normalize_days(order_days):
    """
    Convierte la lista de dias a enteros ORDER_DAY (Domingo=1 ... Sabado=7).
    Acepta nombres en español ('miercoles'), abreviaturas ('mie'), o enteros.
    """
    if not order_days:
        return None
    result = []
    for d in order_days:
        if isinstance(d, int):
            if not 1 <= d <= 7:
                raise ValueError(f"order_day fuera de rango (1-7): {d}")
            result.append(d)
        elif isinstance(d, str):
            key = d.lower().strip()
            if key in DAY_MAP:
                result.append(DAY_MAP[key])
            else:
                try:
                    n = int(key)
                    if not 1 <= n <= 7:
                        raise ValueError
                    result.append(n)
                except ValueError:
                    raise ValueError(
                        f"Dia invalido: {d!r}. Usa nombres en español "
                        f"(lunes, martes, ...) o numeros 1-7 (Domingo=1)."
                    )
        else:
            raise ValueError(f"Tipo de dia no soportado: {type(d).__name__}")
    return result


def _build_where(supplier_id, stores=None, order_days=None) -> str:
    _validate_filters(supplier_id, stores)

    conditions = []

    if supplier_id is not None:
        conditions.append(f"SUPPLIER = {int(supplier_id)}")

    if stores:
        # STORE es numerico -> sin comillas
        vals = ", ".join(str(int(s)) for s in stores)
        conditions.append(f"STORE IN ({vals})")

    order_days = _normalize_days(order_days)
    if order_days:
        vals = ", ".join(str(int(d)) for d in order_days)
        conditions.append(f"ORDER_DAY IN ({vals})")

    return " AND ".join(conditions)


def build_delete_sql(supplier_id, stores=None, order_days=None) -> str:
    return f"DELETE FROM {TABLE_NAME} WHERE {_build_where(supplier_id, stores, order_days)}"


def build_select_sql(supplier_id, stores=None, order_days=None) -> str:
    """SELECT * de los registros que seran eliminados (para respaldo)."""
    return f"SELECT * FROM {TABLE_NAME} WHERE {_build_where(supplier_id, stores, order_days)}"


def build_count_sql(supplier_id, stores=None, order_days=None) -> str:
    return f"SELECT COUNT(*) AS cnt FROM {TABLE_NAME} WHERE {_build_where(supplier_id, stores, order_days)}"


# =============================================
# HELPERS DE PRESENTACION
# =============================================
def _human_summary(supplier_id, stores, order_days) -> str:
    parts = []
    parts.append(f"Proveedor: {supplier_id}" if supplier_id else "Proveedor: TODOS")
    parts.append(f"Tiendas: {', '.join(str(s) for s in stores)}" if stores else "Tiendas: TODAS")
    order_days = _normalize_days(order_days)
    if order_days:
        labels = [DAY_NAMES.get(int(d), str(d)) for d in order_days]
        parts.append(f"Dias: {', '.join(labels)}")
    else:
        parts.append("Dias: TODOS")
    return " | ".join(parts)


def _backup_filename(supplier_id, stores) -> str:
    """Nombre legible del archivo de respaldo segun los filtros."""
    sup = f"sup{supplier_id}" if supplier_id else "supALL"
    if stores:
        st = "st" + "-".join(str(int(s)) for s in stores[:3])
        if len(stores) > 3:
            st += f"+{len(stores)-3}"
    else:
        st = "stALL"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{BACKUP_DIR}/backup_{sup}_{st}_{ts}.sql"


def _extract_count(rows) -> int:
    """Extrae el contador sin importar el tipo de retorno de connection_db."""
    if not rows:
        return 0
    first = rows[0]
    if isinstance(first, dict):
        return int(first.get("cnt") or first.get("CNT") or list(first.values())[0] or 0)
    if isinstance(first, (list, tuple)):
        return int(first[0])
    return int(first)


# =============================================
# TOOL 1: PREVISUALIZAR
# =============================================
@tool("previsualizar_eliminacion", args_schema=PreviewSQLInput)
def previsualizar_eliminacion(
    supplier_id: Optional[int] = None,
    stores: Optional[list] = None,
    order_days: Optional[list] = None,
) -> str:
    """
    Muestra el resumen de los datos que serian eliminados.
    Usalo SIEMPRE antes de confirmar la eliminacion.
    Se acepta filtrar por proveedor, por tienda(s), por dia(s) o combinaciones.
    """
    try:
        summary = _human_summary(supplier_id, stores, order_days)
        count_sql = build_count_sql(supplier_id, stores, order_days)
    except ValueError as e:
        return f"Filtros invalidos: {e}"

    try:
        rows = connection_db(DB_NAME, count_sql)
        count = _extract_count(rows)
        count_msg = f"Se eliminarian {count} registro(s)."
    except Exception as e:
        count_msg = f"(No se pudo contar registros: {e})"

    return (
        f"PREVISUALIZACION\n"
        f"{summary}\n\n"
        f"{count_msg}\n"
        f"Confirmas? Responde 'si, eliminar' para proceder."
    )


# =============================================
# TOOL 2: ELIMINAR con backup + correo
# =============================================
@tool("eliminar_calendarios", args_schema=DeleteCalendarInput)
def eliminar_calendarios(
    supplier_id: Optional[int] = None,
    stores: Optional[list] = None,
    order_days: Optional[list] = None,
    dry_run: bool = True,
    destinatarios: Optional[list] = None,
) -> str:
    """
    Elimina registros de calendario. Casos de uso soportados:
      - Por proveedor (con o sin tiendas/dias)
      - Por tienda(s) sin proveedor: borra de TODOS los proveedores de esa(s) tienda(s)
      - Combinaciones
    REGLA DE SEGURIDAD: hay que indicar al menos supplier_id o stores.

    Flujo:
    1) Trae los registros que seran eliminados (SELECT *).
    2) Genera respaldo .sql con INSERTs reversibles.
    3) Ejecuta el DELETE (solo si dry_run=False).
    4) Envia correo con resumen + adjunta el respaldo.

    IMPORTANTE: dry_run=True por defecto. Pasa dry_run=False para ejecutar.
    """
    try:
        summary    = _human_summary(supplier_id, stores, order_days)
        delete_sql = build_delete_sql(supplier_id, stores, order_days)
        select_sql = build_select_sql(supplier_id, stores, order_days)
    except ValueError as e:
        return f"Filtros invalidos: {e}"

    to_addrs = destinatarios or DEFAULT_TO

    # --- 1. Traer los registros que seran eliminados -------------------
    try:
        head, body = connection_db(DB_NAME, select_sql, heading="Y")
    except Exception as e:
        return f"ERROR consultando registros: {e}\nSQL: {select_sql}"

    if not body:
        return (
            f"Sin registros para eliminar.\n"
            f"{summary}\n"
            f"SQL ejecutado: {select_sql}\n\n"
            f"Revisa los filtros (proveedor / tienda / dia)."
        )

    # --- 2. Generar archivo SQL de respaldo (INSERTs) ------------------
    backup_path = _backup_filename(supplier_id, stores)
    try:
        create_sql(backup_path, TABLE_NAME, head, body)
    except Exception as e:
        return f"ERROR generando backup ({backup_path}): {e}"

    # --- 3. Dry-run: solo mostrar lo que haria -------------------------
    if dry_run:
        return (
            f"SIMULACION (dry_run=True)\n"
            f"{summary}\n"
            f"Registros que se eliminarian: {len(body)}\n"
            f"Backup generado (preventivo): {backup_path}\n"
            f"SQL: {delete_sql}\n\n"
            f"Para ejecutar realmente, llama con dry_run=False."
        )

    # --- 4. Ejecutar DELETE real ---------------------------------------
    try:
        result = connection_db(DB_NAME, delete_sql)
        # connection_db con DML retorna (None, rows_affected)
        if isinstance(result, tuple) and len(result) == 2 and result[0] is None:
            rows_affected = result[1]
        else:
            rows_affected = len(body)  # fallback defensivo
    except Exception as e:
        return (
            f"ERROR al eliminar: {e}\n"
            f"El backup quedo guardado en: {backup_path}\n"
            f"SQL intentado: {delete_sql}"
        )

    # --- 5. Construir y enviar correo ----------------------------------
    prov_lbl = f"prov {supplier_id}" if supplier_id else "TODOS los proveedores"
    asunto = f"[Lara bot] Eliminacion de Calendario {prov_lbl} - {rows_affected} reg."

    head_html = "".join(
        f"<th style='border:1px solid #ccc;padding:4px 8px;"
        f"background:#1F4E78;color:#fff;font-size:12px;'>{h}</th>"
        for h in head
    )
    rows_html = "".join(
        "<tr>" + "".join(
            f"<td style='border:1px solid #ccc;padding:4px 8px;font-size:12px;'>{c}</td>"
            for c in fila
        ) + "</tr>"
        for fila in body[:50]
    )
    extra_msg = (
        f"<p><i>Se muestran las primeras 50 filas. Total eliminado: {rows_affected}. "
        f"El respaldo completo va adjunto.</i></p>"
        if len(body) > 50 else ""
    )

    cuerpo_html = f"""
    <html><body style="font-family:Arial,sans-serif;color:#222;">
      <p><b>Resumen:</b> {summary}</p>
      <p><b>Registros eliminados:</b> {rows_affected}</p>
      <h3 style="color:#1F4E78;">Detalle de registros eliminados</h3>
      <table style="border-collapse:collapse;">
        <thead><tr>{head_html}</tr></thead>
        <tbody>{rows_html}</tbody>
      </table>
      {extra_msg}
      <hr><p style="font-size:11px;color:#888;">
        Mensaje automatico - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
      </p>
    </body></html>
    """

    try:
        send_email(MAIL_SENDER, to_addrs, asunto, cuerpo_html, adjuntos=backup_path)
        mail_msg = f"Correo enviado a: {', '.join(to_addrs)}"
    except Exception as e:
        mail_msg = f"Correo NO enviado: {e}"

    return (
        f"ELIMINACION EXITOSA\n"
        f"{summary}\n"
        f"Registros eliminados: {rows_affected}\n"
        f"Backup: {backup_path}\n"
        f"{mail_msg}"
    )