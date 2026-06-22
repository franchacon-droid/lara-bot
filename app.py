import os
import pandas as pd
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
from agent import procesar_mensaje

app = Flask(__name__)
CORS(app)


def nombre_corto(nombre_completo: str) -> str:
    """De 'FRAN HERNAN CHACON RODRIGUEZ' devuelve 'FRAN CHACON'.
    Toma la primera palabra (primer nombre) y la tercera (primer apellido).
    Si el nombre tiene menos de 3 palabras, devuelve lo que haya."""
    partes = nombre_completo.strip().split()
    if len(partes) >= 3:
        return f"{partes[0]} {partes[2]}"   # primer nombre + primer apellido
    return nombre_completo.strip()          # fallback: devuelve tal cual

# ── Carpetas ──────────────────────────────────────────────────────────────────
UPLOAD_FOLDER    = 'uploads'
TEMPLATES_FOLDER = 'templates_excel'
os.makedirs(UPLOAD_FOLDER,    exist_ok=True)
os.makedirs(TEMPLATES_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER']      = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024   # 16 MB


# ── Descarga de plantillas ────────────────────────────────────────────────────
@app.route("/download/<filename>", methods=["GET"])
def download_file(filename):
    try:
        return send_from_directory(TEMPLATES_FOLDER, filename, as_attachment=True)
    except FileNotFoundError:
        return jsonify({"error": "Archivo no encontrado"}), 404


# ── Endpoint principal del bot ────────────────────────────────────────────────
@app.route("/bot", methods=["POST"])
def recibir_mensaje():
    mensaje_usuario  = ""
    info_archivo     = ""
    usuario_nombre   = "Usuario desconocido"

    # ── 1. Procesar archivo Excel si viene adjunto ────────────────────────────
    if 'excel_file' in request.files:
        file = request.files['excel_file']
        if file.filename != '':
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            # Leer SOLO los encabezados del Excel para dárselos al agente
            try:
                df = pd.read_excel(filepath, nrows=0)
                columnas     = df.columns.tolist()
                columnas_str = ", ".join(str(c) for c in columnas)
                print(f"--- Encabezados detectados: {columnas_str}")
            except Exception as e:
                columnas_str = f"No se pudieron leer los encabezados: {e}"
                print(f"--- Error leyendo encabezados: {e}")

            info_archivo = (
                f" [ARCHIVO SUBIDO EN RUTA: '{filepath}']"
                f" [ENCABEZADOS DEL ARCHIVO: {columnas_str}]"
            )

    # ── 2. Extraer mensaje y usuario ──────────────────────────────────────────
    if request.is_json:
        data            = request.get_json()
        mensaje_usuario = data.get('query', '')
        usuario_nombre  = nombre_corto(data.get('user', 'Usuario desconocido'))
    else:
        mensaje_usuario = request.form.get('query', '')
        usuario_nombre  = nombre_corto(request.form.get('user', 'Usuario desconocido'))

    print(f"--- Usuario  : {usuario_nombre}")
    print(f"--- Mensaje  : {mensaje_usuario}")

    # ── 3. Construir prompt completo ──────────────────────────────────────────
    # El agente recibirá el nombre, el mensaje y —si aplica— la ruta + encabezados
    prompt_completo = (
        f"[USUARIO: {usuario_nombre}] "
        f"{mensaje_usuario}"
        f"{info_archivo}"
    ).strip()

    print(f"--- Prompt enviado al agente: {prompt_completo}")

    # ── 4. Llamar al agente y devolver respuesta ──────────────────────────────
    try:
        respuesta = procesar_mensaje(prompt_completo)
        print("--- Respuesta agente:", respuesta)

        # Caso: la herramienta devuelve un archivo para descargar
        if isinstance(respuesta, dict) and respuesta.get("download_file"):
            nombre_archivo = respuesta["download_file"]
            return jsonify({
                "answer"   : respuesta.get("mensaje", "Archivo generado"),
                "file_url" : f"http://10.235.111.31:5000/download/{nombre_archivo}",
                "download" : True
            })

        # Caso normal: texto
        return jsonify({"answer": respuesta})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Arranque ──────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)