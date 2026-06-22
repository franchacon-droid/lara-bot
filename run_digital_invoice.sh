#!/bin/bash
set -Eeuo pipefail

# Directorio del script
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$script_dir"

# Inicializar pyenv si está disponible
if command -v pyenv >/dev/null 2>&1; then
  eval "$(pyenv init -)"
fi

# Logs
log_dir="$script_dir/logs"
mkdir -p "$log_dir"
log_file="$log_dir/run_$(date +%Y%m%d).log"

# Lock para evitar ejecuciones concurrentes (alternativa para macOS)
lock_file="$script_dir/.run_digital_invoice.lock"
if [[ -f "$lock_file" ]]; then
  echo "[$(date +'%F %T')] Otro proceso ya está en ejecución. Saliendo." | tee -a "$log_file"
  exit 0
fi
echo "$$" > "$lock_file"
trap 'rm -f "$lock_file"' EXIT

# Resolver Python: priorizar entorno virtual, luego pyenv, luego $PYTHON_EXE, luego python3/python
venv_python="$script_dir/digitalinvoice3923/bin/python"
if [[ -f "$venv_python" && -x "$venv_python" ]]; then
  python_bin="$venv_python"
  echo "[$(date +'%F %T')] Usando Python del entorno virtual: $python_bin" | tee -a "$log_file"
elif [[ -n "${PYTHON_EXE:-}" && -x "$PYTHON_EXE" ]]; then
  python_bin="$PYTHON_EXE"
  echo "[$(date +'%F %T')] Usando Python desde PYTHON_EXE: $python_bin" | tee -a "$log_file"
elif command -v pyenv >/dev/null 2>&1; then
  # Usar pyenv para obtener la versión correcta de Python
  python_bin="$(pyenv which python)"
  echo "[$(date +'%F %T')] Usando Python desde pyenv: $python_bin" | tee -a "$log_file"
elif command -v python3 >/dev/null 2>&1; then
  python_bin="$(command -v python3)"
  echo "[$(date +'%F %T')] Usando Python3 del sistema: $python_bin" | tee -a "$log_file"
elif command -v python >/dev/null 2>&1; then
  python_bin="$(command -v python)"
  echo "[$(date +'%F %T')] Usando Python del sistema: $python_bin" | tee -a "$log_file"
else
  echo "[$(date +'%F %T')] ERROR: No se encontró Python en entorno virtual, PATH, pyenv, ni en $PYTHON_EXE." | tee -a "$log_file"
  echo "[$(date +'%F %T')] Sugerencia: Ejecute primero ./setup_environment.sh para crear el entorno virtual." | tee -a "$log_file"
  exit 127
fi

# Activar entorno virtual si existe
venv_activate="$script_dir/digitalinvoice3923/bin/activate"
if [[ -f "$venv_activate" ]]; then
  echo "[$(date +'%F %T')] Activando entorno virtual..." | tee -a "$log_file"
  # shellcheck disable=SC1091
  source "$venv_activate"
elif [[ -n "${VENV_PATH:-}" && -f "$VENV_PATH/bin/activate" ]]; then
  echo "[$(date +'%F %T')] Activando entorno virtual desde VENV_PATH..." | tee -a "$log_file"
  # shellcheck disable=SC1091
  source "$VENV_PATH/bin/activate"
fi

echo "[$(date +'%F %T')] Iniciando ejecución de digitalInvoice.py" | tee -a "$log_file"

# Ejecutar digitalInvoice.py
set +e
"$python_bin" "$script_dir/digitalInvoice.py" >> "$log_file" 2>&1
rc1=$?
set -e

if [[ $rc1 -eq 0 ]]; then
  echo "[$(date +'%F %T')] OK: digitalInvoice.py finalizado exitosamente." | tee -a "$log_file"
  
  # Ejecutar Dif_xstore_md_uni.py solo si digitalInvoice.py fue exitoso
  echo "[$(date +'%F %T')] Iniciando ejecución de Dif_xstore_md_uni.py" | tee -a "$log_file"
  
  set +e
  "$python_bin" "$script_dir/Dif_xstore_md_uni.py" >> "$log_file" 2>&1
  rc2=$?
  set -e
  
  if [[ $rc2 -eq 0 ]]; then
    echo "[$(date +'%F %T')] OK: Dif_xstore_md_uni.py finalizado exitosamente." | tee -a "$log_file"
    echo "[$(date +'%F %T')] OK: Proceso completo finalizado exitosamente." | tee -a "$log_file"
    exit 0
  else
    echo "[$(date +'%F %T')] ERROR: Dif_xstore_md_uni.py terminó con código $rc2" | tee -a "$log_file"
    exit $rc2
  fi
else
  echo "[$(date +'%F %T')] ERROR: digitalInvoice.py terminó con código $rc1" | tee -a "$log_file"
  echo "[$(date +'%F %T')] No se ejecutará Dif_xstore_md_uni.py debido al error anterior." | tee -a "$log_file"
  exit $rc1
fi


