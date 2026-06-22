# Digital Invoice System

Sistema de facturación digital que integra con bases de datos Oracle y APIs externas.

## Requisitos del Sistema

- **Python**: 3.9.23
- **Oracle Database**: Compatible con oracledb 1.4.0+
- **Sistema Operativo**: macOS, Linux, Windows
- **pyenv**: Recomendado para gestión de versiones de Python

## Instalación

### Opción 1: Script Automático (Recomendado)

```bash
# Ejecutar el script de configuración
./setup_environment.sh
```

### Opción 2: Instalación Manual

```bash
# 1. Instalar pyenv (si no está instalado)
# macOS: brew install pyenv
# Linux: curl https://pyenv.run | bash

# 2. Instalar Python 3.9.23
pyenv install 3.9.23
pyenv local 3.9.23

# 3. Crear entorno virtual
python -m venv digitalInv3923

# 4. Activar entorno virtual
source digitalInv3923/bin/activate  # macOS/Linux
# o
digitalInv3923\Scripts\activate     # Windows

# 5. Actualizar pip
pip install --upgrade pip

# 6. Instalar dependencias
pip install -r requirements.txt
```

### Opción 3: Instalación con pip (desarrollo)

```bash
# Instalar dependencias directamente
pip install -r requirements.txt

# Para desarrollo, instalar dependencias adicionales si es necesario
pip install pytest black isort mypy
```

## Dependencias Principales

- **oracledb**: 1.4.0+ - Conexión a base de datos Oracle
- **requests**: 2.28.0+ - Cliente HTTP para APIs
- **pandas**: 1.5.0+ - Manipulación de datos
- **sqlalchemy**: 1.4.0+ - ORM para bases de datos
- **openpyxl**: 3.0.0+ - Manejo de archivos Excel
- **numpy**: 1.21.0+ - Computación numérica
- **urllib3**: 1.26.0+ - Cliente HTTP de bajo nivel
- **python-dateutil**: 2.9.0+ - Utilidades para manejo de fechas

## Uso

### 1. Configurar conexión a base de datos

Editar `manifest.json` con las credenciales de tu base de datos Oracle y configuración de la API:

```json
{
  "USUARIO": "tu_usuario_api",
  "PASSWORD": "tu_password_api",
  "LOGIN_URL": "https://qa.unidigital.global/digitalinvoice-core/user/login",
  "DOCUMENTS_URL": "https://qa.unidigital.global/digitalinvoice-core/documents/list?",
  "LOG_FILE": "Diferencias_xstore_uni.log",
  "JSON_FILE": "docs_digital_invoice.json",
  "FETCH_SPECIFIC_MONTH": null,
  "FETCH_ALL": false,
  "XCENTER_VE": {
    "user": "tu_usuario_oracle",
    "password": "tu_password_oracle",
    "server": "tu_servidor",
    "port": "1521",
    "serviceName": "tu_servicio"
  }
}
```

### 2. Configurar opciones de consulta

El sistema soporta tres modos de consulta de documentos, configurados mediante las variables `FETCH_ALL` y `FETCH_SPECIFIC_MONTH` en `manifest.json`:

#### Opción A: Consultar día anterior (por defecto)

```json
{
  "FETCH_ALL": false,
  "FETCH_SPECIFIC_MONTH": null
}
```
Consulta los documentos del día anterior al día actual.

#### Opción B: Consultar mes anterior completo

```json
{
  "FETCH_ALL": true,
  "FETCH_SPECIFIC_MONTH": null
}
```
Consulta todos los documentos del mes anterior completo (desde el día 1 hasta el último día del mes anterior).

#### Opción C: Consultar mes específico

```json
{
  "FETCH_ALL": false,
  "FETCH_SPECIFIC_MONTH": {
    "year": 2024,
    "month": 10
  }
}
```
Consulta todos los documentos de un mes específico. El sistema calculará automáticamente el primer y último día del mes indicado.

**Nota:** Si `FETCH_SPECIFIC_MONTH` tiene un valor válido (objeto con `year` y `month`), esta opción tiene prioridad sobre `FETCH_ALL`.

### 3. Ejecutar el sistema de facturación digital

#### Opción A: Script automatizado (Recomendado)

```bash
# Ejecutar el script completo que incluye ambos procesos
./run_digital_invoice.sh
```

#### Opción B: Ejecución manual

```bash
# Activar entorno virtual
source digitalInv3923/bin/activate

# Ejecutar script principal
python digitalInvoice.py

# Ejecutar análisis de diferencias
python Dif_xstore_md_uni.py
```

## Características Principales

### Paginación Automática

El sistema maneja automáticamente la paginación de resultados de la API. Si la respuesta contiene múltiples páginas (`totalPages > 1`), el sistema iterará sobre todas las páginas para obtener todos los documentos.

### Ajuste de Fechas

Las consultas ajustan automáticamente las fechas:
- **Fecha de inicio**: Se establece a `00:00:01` del día especificado
- **Fecha de fin**: Se establece a `23:59:59` del día especificado

Esto asegura que se capturen todos los documentos del rango de fechas especificado.

### Manejo de Errores

- Reintentos automáticos en caso de errores de red (429, 500, 502, 503, 504)
- Manejo de timeouts con logging detallado
- Validación de respuestas JSON
- Manejo de documentos duplicados (ignora documentos ya existentes)

## Estructura del Proyecto

```
Digital_invoice/
├── digitalInvoice.py          # Script principal de facturación
├── Dif_xstore_md_uni.py       # Análisis de diferencias
├── DbOra.py                   # Cliente Oracle
├── manifest.json              # Configuración del sistema
├── requirements.txt           # Dependencias de producción
├── setup_environment.sh       # Script de instalación
├── run_digital_invoice.sh    # Script de ejecución automatizada
├── insert.sql                 # Query de inserción
├── consulta.sql               # Query de consulta
├── docs_digital_invoice.json  # Documentos procesados (ignorado en git)
├── Diferencias.xlsx           # Reporte de diferencias
├── logs/                      # Directorio de logs
│   └── run_YYYYMMDD.log       # Logs diarios
└── digitalInv3923/            # Entorno virtual (ignorado en git)
```

## Desarrollo

### Instalar dependencias de desarrollo

```bash
# Instalar herramientas de desarrollo
pip install pytest black isort mypy
```

### Ejecutar tests

```bash
pytest
```

### Formatear código

```bash
black .
isort .
```

### Verificar tipos

```bash
mypy .
```

## Compatibilidad

Este proyecto está optimizado para **Python 3.9.23** y utiliza las siguientes versiones de dependencias:

- oracledb: 1.4.0+
- requests: 2.28.0+
- pandas: 1.5.0+
- sqlalchemy: 1.4.0+
- numpy: 1.21.0+
- openpyxl: 3.0.0+
- python-dateutil: 2.9.0+

## Solución de Problemas

### Error de conexión Oracle

1. Verificar que el servidor Oracle esté accesible
2. Confirmar credenciales en `manifest.json`
3. Verificar que el puerto 1521 esté abierto

### Error de dependencias

```bash
# Reinstalar dependencias
pip install --force-reinstall -r requirements.txt
```

### Error de permisos

```bash
# Dar permisos de ejecución a los scripts
chmod +x setup_environment.sh
chmod +x run_digital_invoice.sh
```

### Error de pyenv

```bash
# Si pyenv no está instalado en macOS
brew install pyenv

# Si pyenv no está instalado en Linux
curl https://pyenv.run | bash

# Reiniciar terminal y ejecutar
exec $SHELL
```

### Verificar logs

```bash
# Revisar logs de ejecución
tail -f logs/run_$(date +%Y%m%d).log
# o
tail -f Diferencias_xstore_uni.log
```

### Error ORA-01745: invalid host/bind variable name

Este error ocurre cuando se usa una palabra reservada de Oracle como nombre de variable bind. El sistema ya maneja esto automáticamente mapeando el campo `number` a `documentNumber` en el SQL.

## Archivos Ignorados en Git

Los siguientes archivos y directorios están configurados en `.gitignore`:

- `digitalinvoice3923/` - Entorno virtual de Python
- `__pycache__/` - Cache de Python
- `*.log` - Archivos de log
- `docs_digital_invoice.json` - Archivo JSON con documentos procesados
- `.DS_Store`, `Thumbs.db` - Archivos temporales del sistema

## Autor

**Andros Toro** - Desarrollado en 2025

## Licencia

Este proyecto es de uso interno de la empresa.
