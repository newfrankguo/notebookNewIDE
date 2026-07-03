#!/bin/bash
set -e

# ============================================================
# Notebook IDE - Local Development Setup Script
# Sets up backend + frontend for local development
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "=========================================="
echo "  Notebook IDE - Dev Setup"
echo "=========================================="
echo ""

# --- Check prerequisites ---
echo "[1/5] Checking prerequisites..."

check_command() {
    if ! command -v "$1" &> /dev/null; then
        echo "  ERROR: $1 is not installed. Please install it first."
        exit 1
    fi
    echo "  OK: $1 found"
}

check_command python3
check_command pip3
check_command node
check_command npm

# Check for jlpm (JupyterLab package manager)
if ! command -v jlpm &> /dev/null; then
    echo "  Installing jlpm..."
    pip3 install jupyterlab
fi

# --- Backend setup ---
echo ""
echo "[2/5] Setting up backend..."

cd "${PROJECT_ROOT}/backend"
pip3 install -e ".[dev]"

# Enable the server extension
jupyter server extension enable notebook_ide_backend --py --sys-prefix

# --- Frontend setup ---
echo ""
echo "[3/5] Setting up frontend..."

cd "${PROJECT_ROOT}/frontend"
jlpm install

# --- Build frontend ---
echo ""
echo "[4/5] Building frontend extension..."

jlpm build

# Install the built extension into JupyterLab
jupyter labextension install --no-build "${PROJECT_ROOT}/frontend"
jupyter lab build --minimize=False

# --- Configuration ---
echo ""
echo "[5/5] Configuration..."

CONFIG_DIR="${HOME}/.jupyter"
mkdir -p "${CONFIG_DIR}"
cat > "${CONFIG_DIR}/jupyter_notebook_config.py" << 'PYEOF'
# Notebook IDE configuration
c.ServerApp.jpserver_extensions = {
    'notebook_ide_backend': True,
}
c.ServerApp.token = ''
c.ServerApp.password = ''
c.ServerApp.allow_origin = '*'
c.ServerApp.allow_remote_access = True
c.NotebookApp.token = ''
PYEOF

echo ""
echo "=========================================="
echo "  Setup Complete!"
echo "=========================================="
echo ""
echo "To start development:"
echo "  1. Start jupyter-server:"
echo "     jupyter lab --NotebookApp.token=''"
echo ""
echo "  2. For frontend dev (hot reload):"
echo "     cd ${PROJECT_ROOT}/frontend"
echo "     jlpm watch"
echo ""
echo "  3. Open http://localhost:8888/lab"
echo ""
echo "Environment variables (optional):"
echo "  export KERNEL_GATEWAY_URL=http://localhost:9000"
echo "  export IDLE_TIMEOUT_SECONDS=300"
echo "  export MAX_PODS_PER_USER=3"
