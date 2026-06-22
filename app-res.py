import os
from flask import send_from_directory
from flask import Flask, request, jsonify
from flask_cors import CORS
#from functions.funtions import connection_db,connection_db_procedure,crear_en_excel,create_sql,send_email
from werkzeug.utils import secure_filename
from agent import procesar_mensaje

app = Flask(__name__)
CORS(app)

TEMPLATES_FOLDER = 'templates_excel'
os.makedirs(TEMPLATES_FOLDER, exist_ok=True)

@app.route("/download/<filename>", methods=["GET"])
def download_file(filename):
    try:
        # Esto sirve el archivo físicamente desde la carpeta
        return send_from_directory(TEMPLATES_FOLDER, filename, as_attachment=True)
    except FileNotFoundError:
        return jsonify({"error": "Archivo no encontrado"}), 404

# Configuración de subida
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 

@app.route("/bot", methods=["POST"])
def recibir_mensaje():
    mensaje_usuario = ""
    info_archivo = ""
    
    # 1. Manejo de Archivos (Solo guardar y obtener ruta)
    if 'excel_file' in request.files:
        file = request.files['excel_file']
        if file.filename != '':
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            # Solo le decimos al agente dónde está el archivo
            info_archivo = f" [ARCHIVO SUBIDO EN RUTA: '{filepath}']"
    user=request.form.get('user')
    print(user)
    print("--- JSON Data ---")
    try:
        print(request.get_json())
    except Exception:
        print("No es un JSON válido o el Content-Type no es application/json")

    # 3. Ver los argumentos en la URL (?query=hola)
    print("--- URL Args ---")
    print(request.args)
    # 2. Manejo del mensaje de texto
    if request.is_json:
        data = request.get_json()

        # Extraes ambos valores del diccionario 'data'
        mensaje_usuario = data.get('query', '')
        usuario_nombre = data.get('user', 'Usuario desconocido')
        
        print(f"Mensaje: {mensaje_usuario}")
        print(f"Usuario: {usuario_nombre}")

    elif request.form.get('query'):
        # Esto solo se ejecutará si NO es JSON y viene de un formulario
        mensaje_usuario = request.form.get('query')
        usuario_nombre = request.form.get('user')

    # 3. Construir el prompt final
    # Ejemplo: "Quiero cargar estos pedidos [ARCHIVO SUBIDO EN RUTA: 'uploads/archivo.xlsx']"
    prompt_completo = f"{mensaje_usuario}{info_archivo}".strip()
    
    print(f"--- Prompt enviado al agente: {prompt_completo}")

    try:
        respuesta = procesar_mensaje(prompt_completo)
        print("Respuesta agente:", respuesta)
        
        #  NUEVO → cuando la tool devuelve JSON
        if isinstance(respuesta, dict) and respuesta.get("download_file"):
        
            nombre_archivo = respuesta["download_file"]
        
            return jsonify({
                "answer": respuesta.get("mensaje", "Archivo generado"),
                "file_url": f"http://10.235.111.31:5000/download/{nombre_archivo}",
                "download": True
            })
        
        #  fallback si el agente devuelve texto normal
        return jsonify({"answer": respuesta})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)