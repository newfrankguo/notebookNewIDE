FROM python:3.10-slim

LABEL maintainer="notebook-ide"
LABEL description="Jupyter Kernel Gateway - remote kernel proxy"

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install jupyter-kernel-gateway
RUN pip install --no-cache-dir \
    jupyter-kernel-gateway==2.5.* \
    jupyter-server==2.7.* \
    jupyter-client==8.3.* \
    notebook==7.0.* \
    pyzmq==25.1.*

# Gateway config
RUN mkdir -p /etc/jupyter
COPY <<'EOF' /etc/jupyter/jupyter_kernel_gateway_config.py
c.KernelGatewayApp.api = 'kernel_gateway'
c.KernelGatewayApp.ip = '0.0.0.0'
c.KernelGatewayApp.port = 8888
c.KernelGatewayApp.max_kernels = 0  # unlimited
c.KernelGatewayApp.base_url = ''
c.KernelGatewayApp.allow_origin = '*'
c.KernelGatewayEnvApp.env_process_whitelist = [
    'JUPYTER_DATA_DIR',
    'PYTHONPATH',
    'CONDA_DEFAULT_ENV',
]
EOF

EXPOSE 8888

WORKDIR /etc/jupyter

CMD ["jupyter", "kernelgateway", "--config=/etc/jupyter/jupyter_kernel_gateway_config.py"]
