FROM nvidia/cuda:11.8.0-cudnn8-runtime-ubuntu22.04

LABEL maintainer="notebook-ide"
LABEL description="GPU notebook kernel image (Python 3.10 + PyTorch)"

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.10 \
    python3-pip \
    python3.10-dev \
    build-essential \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/bin/python3.10 /usr/bin/python \
    && ln -sf /usr/bin/pip3 /usr/bin/pip

# Jupyter kernel packages
RUN pip install --no-cache-dir \
    ipykernel==6.25.* \
    ipython==8.14.* \
    && python -m ipykernel install --name python3-gpu --display-name "Python 3.10 (GPU)"

# PyTorch with CUDA support
RUN pip install --no-cache-dir \
    torch==2.0.1+cu118 \
    --index-url https://download.pytorch.org/whl/cu118

# Common data science + ML packages
RUN pip install --no-cache-dir \
    numpy==1.25.* \
    pandas==2.1.* \
    matplotlib==3.7.* \
    scikit-learn==1.3.* \
    scipy==1.11.* \
    seaborn==0.12.* \
    transformers==4.34.* \
    datasets==2.14.* \
    accelerate==0.24.* \
    jupyter-client==8.3.* \
    pyzmq==25.1.*

# Working directory
RUN mkdir -p /home/jupyter/work
WORKDIR /home/jupyter/work

EXPOSE 8888

CMD ["python", "-m", "ipykernel_launcher", "-f", "{connection_file}"]
