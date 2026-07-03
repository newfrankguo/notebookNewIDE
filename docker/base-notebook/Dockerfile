FROM python:3.10-slim

LABEL maintainer="notebook-ide"
LABEL description="Base notebook kernel image (Python 3.10)"

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    curl \
    vim \
    && rm -rf /var/lib/apt/lists/*

# Jupyter kernel packages
RUN pip install --no-cache-dir \
    ipykernel==6.25.* \
    ipython==8.14.* \
    && python -m ipykernel install --name python3 --display-name "Python 3.10"

# Common data science packages
RUN pip install --no-cache-dir \
    numpy==1.25.* \
    pandas==2.1.* \
    matplotlib==3.7.* \
    scikit-learn==1.3.* \
    scipy==1.11.* \
    seaborn==0.12.*

# Kernel gateway helper
RUN pip install --no-cache-dir \
    jupyter-client==8.3.* \
    pyzmq==25.1.*

# Working directory for user code
RUN mkdir -p /home/jupyter/work
WORKDIR /home/jupyter/work

# Expose kernel communication port
EXPOSE 8888

# Start kernel gateway listener
CMD ["python", "-m", "ipykernel_launcher", "-f", "{connection_file}"]
