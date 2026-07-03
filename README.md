# Notebook IDE - Cloud Multi-User JupyterLab with K8s Lazy Kernel

A cloud-based multi-user JupyterLab Notebook IDE that creates Kubernetes kernel containers on-demand (lazy creation) — opening an editor does NOT create a Pod; only running a cell triggers K8s resource allocation.

## Architecture Overview

```
┌──────────────────────────────────────────────────────────────────┐
│                        User Browser                               │
│                   JupyterLab Frontend (Extension)                 │
└────────────────────────┬─────────────────────────────────────────┘
                         │ HTTP / WebSocket
┌────────────────────────▼─────────────────────────────────────────┐
│              Business Backend (jupyter-server)                    │
│   ┌──────────────┬──────────────┬──────────────┬──────────────┐  │
│   │ Resource     │ K8s Pod      │ Kernel       │ Quota        │  │
│   │ Spec CRUD    │ Allocation   │ Gateway Proxy│ Validation   │  │
│   └──────────────┴──────────────┴──────────────┴──────────────┘  │
└──────────┬───────────────────────────────────┬───────────────────┘
           │                                    │
┌──────────▼──────────┐          ┌─────────────▼──────────────────┐
│   Kernel Gateway     │          │     K8s API Server              │
│  (Jupyter Kernel     │◄─────────┤   Pod / PVC / Service          │
│   Gateway)           │  WS      │   Namespace isolation           │
└──────────────────────┘          └────────────────────────────────┘
                                           │
                              ┌────────────▼────────────┐
                              │   Kernel Pods (per user) │
                              │   py310 / gpu / torch    │
                              └─────────────────────────┘
```

### Core Layers

| Layer | Technology | Responsibility |
|-------|-----------|----------------|
| Frontend | JupyterLab 4.x Extension (TypeScript) | Intercept run-cell, resource dialog, pod progress, metadata persistence |
| Backend | jupyter-server Extension (Python) | REST API, K8s scheduling, quota, lifecycle |
| Kernel Gateway | Jupyter Kernel Gateway | Remote kernel proxy, WebSocket |
| Scheduling | Python Kubernetes SDK | Pod/PVC/Service CRUD, namespace isolation |
| Storage | K8s PVC + StorageClass | Persistent user code & environment cache |

### Lazy Creation Flow

1. User opens `.ipynb` — JupyterLab renders editor only, **no Pod, no Kernel**
2. User clicks **Run Cell** — frontend detects no active kernel
3. **Resource config dialog** appears (CPU, memory, GPU, image)
4. Frontend calls `POST /api/lazy-k8s/allocate`
5. Backend validates quota → creates Pod + PVC + Service via K8s SDK
6. Pod ready → backend registers remote kernel to KernelGateway
7. Frontend establishes WebSocket to kernel, executes code
8. Idle 5 min / manual close → backend deletes Pod, releases resources

## Project Structure

```
notebookIDE/
├── docker/          # Base images: py310, gpu/torch, jupyter-gateway
├── k8s/             # K8s manifests: namespace, rbac, deployments, storage
├── backend/         # jupyter-server Python extension
├── frontend/        # JupyterLab TypeScript extension
└── scripts/         # Deploy & dev-setup scripts
```

## Prerequisites

- K8s cluster 1.22+ (GPU nodes optional)
- `kubectl` configured
- Python 3.10+
- Node.js 18+ (for frontend build)
- Docker (for image builds)

## Quick Start

### Local Development

```bash
# 1. Setup backend
cd backend && pip install -e .

# 2. Setup frontend
cd frontend && jlpm install && jlpm build

# 3. Start jupyter-server with extension
jupyter server --ServerApp.jpserver_extensions="notebook_ide_backend"=True
```

Or use the setup script:

```bash
bash scripts/dev-setup.sh
```

### Deploy to K8s

```bash
bash scripts/deploy.sh
```

## Configuration

Key settings (override via environment variables or ConfigMap):

| Setting | Default | Description |
|---------|---------|-------------|
| `IDLE_TIMEOUT_SECONDS` | 300 | Pod idle auto-recycle timeout |
| `NAMESPACE_PREFIX` | `notebook-user` | K8s namespace prefix per user |
| `KERNEL_GATEWAY_URL` | `http://kernel-gateway:8888` | Kernel Gateway service URL |
| `DEFAULT_PVC_SIZE` | `10Gi` | Default PVC size per user |
| `MAX_PODS_PER_USER` | 3 | Max concurrent pods per user |
| `MAX_MEMORY_PER_USER` | `16Gi` | Max total memory per user |
| `MAX_GPU_PER_USER` | 1 | Max GPU count per user |

## License

MIT
