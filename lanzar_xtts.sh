#!/bin/bash
# ==============================================================================
# Script de Lanzamiento DevOps Premium para Coqui XTTS v2 Studio Pro
# ==============================================================================
# Características:
# 1. Modo estricto de control de errores (set -euo pipefail)
# 2. Detección y terminación automática de procesos huérfanos en puerto 5002
# 3. Fallback inteligente para la activación del entorno Conda
# 4. Monitoreo y registro de PID del servidor en xtts.pid
# 5. Detección proactiva de hardware de aceleración NVIDIA CUDA
# ==============================================================================

set -euo pipefail

# Resolver directorio base de forma absoluta
BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$BASE_DIR/xtts.pid"
PORT=5002
ENV_NAME="xtts"
CONDA_PATH="/home/caraveliko/.miniforge3/bin/conda"

echo "========================================================"
echo "🛡️  Iniciando Coqui XTTS v2 Studio Pro en Modo DevOps"
echo "========================================================"

# 1. Detección e inicialización proactiva de Hardware GPU
if command -v nvidia-smi &> /dev/null; then
    echo "⚡ Hardware detectado: $(nvidia-smi --query-gpu=name --format=csv,noheader | head -n 1)"
else
    echo "⚠️  Advertencia: nvidia-smi no detectado. Se intentará carga directa de CUDA."
fi

# 2. Control de puertos huérfanos (Evita colisiones de sockets)
PID_ON_PORT=$(lsof -t -i :$PORT || true)
if [ -n "$PID_ON_PORT" ]; then
    echo "🧹 Advertencia: El puerto $PORT ya está ocupado por el PID $PID_ON_PORT."
    echo "   Terminando el proceso huérfano de forma segura..."
    kill -9 $PID_ON_PORT || true
    sleep 1.5
fi

# 3. Activación robusta de entorno virtual (.venv local o Conda)
if [ -f "$BASE_DIR/.venv/bin/activate" ]; then
    echo "🔄 Activando entorno virtual local: $BASE_DIR/.venv..."
    # shellcheck disable=SC1091
    source "$BASE_DIR/.venv/bin/activate"
elif [ -f "$CONDA_PATH" ]; then
    echo "🔄 Activando Conda desde ruta configurada: $CONDA_PATH..."
    eval "$($CONDA_PATH 'shell.bash' 'hook')"
    conda activate "$ENV_NAME"
elif command -v conda &> /dev/null; then
    echo "🔄 Activando Conda desde PATH de sistema..."
    eval "$(conda shell.bash hook)"
    conda activate "$ENV_NAME"
else
    echo "❌ Error fatal: No se detectó .venv ni instalación de Conda. Cancela el script."
    exit 1
fi

# 4. Variables de entorno obligatorias para ejecución CUDA
export CUDA_VISIBLE_DEVICES=0
export COQUI_TOS_AGREED=1
export PORT=$PORT
export HOST="0.0.0.0"
export WP_HOST="wordpress.lan"
export LOG_LEVEL="INFO"

echo "🚀 Iniciando servidor de Uvicorn en http://localhost:$PORT..."
echo "--------------------------------------------------------"

# 5. Ejecución supervisada con control de PID (DevOps pattern)
python "$BASE_DIR/app.py" &
APP_PID=$!

# Escribir el PID en el archivo lock
echo "$APP_PID" > "$PID_FILE"
echo "✅ Servidor iniciado con PID: $APP_PID (Registrado en xtts.pid)"

# Atrapar señales de terminación (SIGINT/SIGTERM) para apagado ordenado
cleanup() {
    echo -e "\n🧹 Recibida señal de parada. Apagando servidor Uvicorn (PID: $APP_PID)..."
    kill "$APP_PID" 2>/dev/null || true
    rm -f "$PID_FILE"
    echo "👋 Apagado ordenado finalizado."
    exit 0
}
trap cleanup SIGINT SIGTERM

# Esperar sincronizadamente a la ejecución de Python
wait "$APP_PID"
