#!/bin/bash
set -e

# ============================================================
# Notebook IDE - K8s Deployment Script
# Deploys all manifests and builds/pushes Docker images
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# Configuration
REGISTRY="${REGISTRY:-}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
NAMESPACE="${NAMESPACE:-notebook-ide}"

echo "=========================================="
echo "  Notebook IDE - K8s Deployment"
echo "=========================================="
echo "Registry:  ${REGISTRY:-local}"
echo "Tag:       ${IMAGE_TAG}"
echo "Namespace: ${NAMESPACE}"
echo ""

# --- Step 1: Build Docker images ---
echo "[1/5] Building Docker images..."

BUILD_IMAGES=(
    "base-notebook:docker/base-notebook"
    "gpu-notebook:docker/gpu-notebook"
    "jupyter-gateway:docker/jupyter-gateway"
)

for entry in "${BUILD_IMAGES[@]}"; do
    image_name="${entry%%:*}"
    dockerfile_dir="${entry##*:}"
    full_tag="${REGISTRY}${image_name}:${IMAGE_TAG}"
    echo "  Building ${full_tag}..."
    docker build -t "${full_tag}" "${PROJECT_ROOT}/${dockerfile_dir}"
done

# --- Step 2: Push images (if registry set) ---
if [ -n "${REGISTRY}" ]; then
    echo ""
    echo "[2/5] Pushing images to registry..."
    for entry in "${BUILD_IMAGES[@]}"; do
        image_name="${entry%%:*}"
        full_tag="${REGISTRY}${image_name}:${IMAGE_TAG}"
        echo "  Pushing ${full_tag}..."
        docker push "${full_tag}"
    done
else
    echo ""
    echo "[2/5] Skipping push (no registry set)"
fi

# --- Step 3: Apply K8s manifests ---
echo ""
echo "[3/5] Applying K8s manifests..."

MANIFESTS=(
    "k8s/namespace.yaml"
    "k8s/rbac.yaml"
    "k8s/storageclass.yaml"
    "k8s/configmap.yaml"
    "k8s/kernel-gateway-deployment.yaml"
    "k8s/jupyter-server-deployment.yaml"
)

for manifest in "${MANIFESTS[@]}"; do
    echo "  Applying ${manifest}..."
    kubectl apply -f "${PROJECT_ROOT}/${manifest}"
done

# --- Step 4: Wait for deployments ---
echo ""
echo "[4/5] Waiting for deployments to be ready..."

kubectl -n "${NAMESPACE}" rollout status deployment/kernel-gateway --timeout=300s
kubectl -n "${NAMESPACE}" rollout status deployment/jupyter-server --timeout=300s

# --- Step 5: Show status ---
echo ""
echo "[5/5] Deployment complete!"
echo ""
echo "Pods:"
kubectl -n "${NAMESPACE}" get pods
echo ""
echo "Services:"
kubectl -n "${NAMESPACE}" get svc
echo ""
echo "Access JupyterLab:"
kubectl -n "${NAMESPACE}" port-forward svc/jupyter-server 8888:8888
echo "Then open: http://localhost:8888"
