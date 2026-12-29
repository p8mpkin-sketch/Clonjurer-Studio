ARG PYTHON_BASE=python:3.13-slim-bookworm
ARG STUDIO_RUNTIME=runtime
FROM ${PYTHON_BASE} AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/browsers \
    PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /opt/clonjurer
COPY requirements.txt /tmp/requirements.txt
RUN pip install --only-binary=:all: -r /tmp/requirements.txt
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Retries=3 update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      libatomic1 libasound2 libatk-bridge2.0-0 libatk1.0-0 libatspi2.0-0 libcairo2 libcups2 \
      libdbus-1-3 libdrm2 libgbm1 libglib2.0-0 libnspr4 libnss3 libpango-1.0-0 \
      libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 \
      libxrandr2 libxrender1 libxshmfence1 libgl1 libsm6 fonts-liberation \
      fonts-noto-cjk fonts-noto-color-emoji tzdata ffmpeg espeak-ng \
 && rm -rf /var/lib/apt/lists/*
RUN python -m playwright install --only-shell chromium
RUN pip check && python -c 'import cv2, rapidocr_onnxruntime, playwright, flask, numpy, waitress, paramiko, pptx, docx, trimesh, pypdf' \
 && useradd --create-home --uid 10001 studio && install -d -o studio -g studio /data
ENV CLONER_DATA_DIR=/data CLONER_SECRET_FILE=/data/.secret_key CLONER_HOST=0.0.0.0 \
    CLONER_PORT=8899 CLONER_PREVIEW_PORT=8900 TZ=Asia/Singapore
USER studio
FROM ${STUDIO_RUNTIME} AS platform
COPY app.py config.py models.py ./
COPY core/ core/
COPY templates/ templates/
COPY static/ static/
COPY static_vendor/ static_vendor/
EXPOSE 8899 8900
HEALTHCHECK --start-period=25s --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request,os; urllib.request.urlopen('http://127.0.0.1:'+os.environ['CLONER_PORT']+'/healthz',timeout=4).read()"
CMD ["python","app.py"]
