#!/bin/bash

# ==========================================
# Bot Project Setup Script
# ==========================================

# Configuración de variables
VENV_NAME="venv"
PYTHON_VERSION="3.9.23"
MAIN_FILE="app.py"  # Cambia esto al nombre de tu archivo principal (ej. bot.py)

echo "=== Setup para el Proyecto: Bot ==="
echo "Configurando entorno para Python $PYTHON_VERSION con pyenv"

# 1. Verificar si pyenv está instalado
if ! command -v pyenv &> /dev/null; then
    echo "ERROR: pyenv no está instalado. Por favor, instálalo primero."
    echo "Visita: https://github.com/pyenv/pyenv#installation"
    exit 1
fi

# 2. Configurar versión de Python local
echo "Estableciendo versión de Python a $PYTHON_VERSION..."
pyenv local $PYTHON_VERSION

# 3. Instalar la versión de Python si no existe
if ! pyenv versions | grep -q "$PYTHON_VERSION"; then
    echo "Instalando Python $PYTHON_VERSION con pyenv (esto puede tardar unos minutos)..."
    pyenv install $PYTHON_VERSION
fi

# 4. Obtener la ruta de Python desde pyenv
python_path=$(pyenv which python)
echo "Usando Python en: $python_path"

# 5. Crear el entorno virtual si no existe
if [ ! -d "$VENV_NAME" ]; then
    echo "Creando entorno virtual '$VENV_NAME'..."
    $python_path -m venv $VENV_NAME
fi

# 6. Activar el entorno virtual
echo "Activando el entorno virtual..."
source $VENV_NAME/bin/activate

# 7. Actualizar pip e instalar dependencias
echo "Actualizando pip..."
pip install --upgrade pip

if [ -f "requirements.txt" ]; then
    echo "Instalando dependencias desde requirements.txt..."
    pip install -r requirements.txt
else
    echo "AVISO: No se encontró requirements.txt. Saltando instalación de dependencias."
fi

echo "---"
echo "=== ¡Configuración Completada! ==="
echo "Para activar el entorno manualmente, usa:"
echo "source $VENV_NAME/bin/activate"
echo ""
echo "Para ejecutar tu bot:"
echo "python $MAIN_FILE"
echo "---"