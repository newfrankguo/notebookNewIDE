# Notebook IDE 运行资源配置指南

Notebook IDE 的运行资源配置分**管理员级**和**用户级**两个层面。

---

## 1. 管理员级 — 系统配置（环境变量 / ConfigMap）

所有系统级行为通过环境变量驱动，定义在 `backend/notebook_ide_backend/config.py` 的 `NotebookIDEConfig` 中。

### 本地开发

在启动 JupyterLab 前设置环境变量即可，例如（PowerShell）：

```powershell
$env:KERNEL_GATEWAY_URL = "http://localhost:8889"
$env:IDLE_TIMEOUT_SECONDS = "600"
$env:MAX_PODS_PER_USER = "5"
$env:RESOURCE_SPECS = '[{"name":"small","display_name":"Small","cpu":"1","memory":"2Gi","gpu":0,"image":"base-notebook:latest","description":"test"}]'
```

### K8s 部署

在 `k8s/configmap.yaml` 中配置，通过 `envFrom` 注入到容器。

### 可配置的关键项

| 变量 | 默认值 | 说明 |
|---|---|---|
| `RESOURCE_SPECS` | 4 档预设 | **用户可选的资源规格列表**（JSON），含 CPU/内存/GPU/镜像 |
| `IDLE_TIMEOUT_SECONDS` | 300 | 空闲多久后自动回收 Pod |
| `IDLE_CHECK_INTERVAL_SECONDS` | 60 | 空闲检查间隔 |
| `MAX_PODS_PER_USER` | 3 | 每用户最大 Pod 数 |
| `MAX_MEMORY_PER_USER` | 16Gi | 每用户内存上限 |
| `MAX_GPU_PER_USER` | 1 | 每用户 GPU 上限 |
| `MAX_CPU_PER_USER` | 8 | 每用户 CPU 上限 |
| `DEFAULT_PVC_SIZE` | 10Gi | 持久化存储大小 |
| `STORAGE_CLASS_NAME` | notebook-ide-storage | StorageClass 名称 |
| `NAMESPACE_PREFIX` | notebook-user | 用户命名空间前缀 |
| `KERNEL_GATEWAY_URL` | http://kernel-gateway:8888 | Kernel Gateway 地址 |
| `POD_CREATION_TIMEOUT_SECONDS` | 120 | Pod 创建超时 |
| `POD_TERMINATION_GRACE_PERIOD` | 30 | Pod 终止宽限期 |
| `LOG_LEVEL` | INFO | 日志级别 |

### RESOURCE_SPECS（核心配置）

`RESOURCE_SPECS` 是最核心的配置 — 它定义了用户在分配 Kernel 时能选哪些资源档位。当前默认有 small / medium / large / gpu 四档：

| 档位 | CPU | 内存 | GPU | 镜像 | 说明 |
|---|---|---|---|---|---|
| small | 1 | 2Gi | 0 | base-notebook:latest | 轻量任务，数据探索 |
| medium | 2 | 4Gi | 0 | base-notebook:latest | 标准数据分析，ML 训练 |
| large | 4 | 8Gi | 0 | base-notebook:latest | 重型计算，大数据集 |
| gpu | 4 | 16Gi | 1 | gpu-notebook:latest | 深度学习，GPU 加速 |

要新增或修改档位，只需修改 `RESOURCE_SPECS` 环境变量为一个 JSON 数组即可，无需改代码。JSON 格式如下：

```json
[
  {
    "name": "small",
    "display_name": "Small (1 CPU, 2Gi RAM)",
    "cpu": "1",
    "memory": "2Gi",
    "gpu": 0,
    "image": "base-notebook:latest",
    "description": "Lightweight tasks, data exploration"
  }
]
```

---

## 2. 用户级 — JupyterLab 界面中的资源选择

用户在 JupyterLab 中点击 **Run Cell**（但没有活跃 Kernel）时，前端会弹出资源配置对话框（`ResourceConfigPanel` 组件）：

1. 显示所有可用资源档位卡片（CPU、内存、GPU、镜像信息）
2. 用户选择一个档位后点击 **"Allocate Kernel"**
3. 后端开始创建 K8s Pod（配额校验 → PVC → Pod → Kernel 注册）
4. 进度由 `ProgressIndicator` 组件实时展示

用户的选择还会持久化到 notebook 的 metadata（`k8s_resources` 字段），下次打开同一个 notebook 时自动恢复上次选的档位。

---

## 3. 敏感配置

涉及密钥的配置不放在 ConfigMap，而是通过 K8s Secret `notebook-ide-secrets` 注入：

| 变量 | 说明 |
|---|---|
| `KUBE_CONFIG_B64` | base64 编码的 kubeconfig |
| `KUBE_CONFIG_FILE` | 或直接指定 kubeconfig 文件路径 |
| `OAUTH_CLIENT_ID` | OAuth2 客户端 ID |
| `OAUTH_CLIENT_SECRET` | OAuth2 客户端密钥 |

---

## 4. 配置架构总结

```
管理员
  │
  ├── 环境变量 / ConfigMap (k8s/configmap.yaml)
  │     ├── RESOURCE_SPECS (定义可选资源档位)
  │     ├── 配额限制 (MAX_PODS/MEMORY/GPU/CPU_PER_USER)
  │     ├── 超时策略 (IDLE_TIMEOUT, POD_CREATION_TIMEOUT)
  │     └── 基础设施 (KERNEL_GATEWAY_URL, NAMESPACE_PREFIX, PVC)
  │
  ├── Secret (notebook-ide-secrets)
  │     ├── KUBE_CONFIG_B64 / KUBE_CONFIG_FILE
  │     └── OAUTH_CLIENT_ID / OAUTH_CLIENT_SECRET
  │
  ▼
用户 (JupyterLab 界面)
  │
  ├── ResourceConfigPanel 对话框
  │     └── 从 RESOURCE_SPECS 定义的档位中选择
  │
  └── notebook metadata (k8s_resources)
        └── 记住用户上次选择的档位
```

**关键文件**：
- 系统配置：`backend/notebook_ide_backend/config.py`
- K8s ConfigMap：`k8s/configmap.yaml`
- 资源选择 UI：`frontend/src/widgets/ResourceConfigPanel.tsx`
- 资源对话框逻辑：`frontend/src/plugins/resource-dialog.tsx`
