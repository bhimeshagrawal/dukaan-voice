FROM node:24-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y --no-install-recommends git libgomp1 libsndfile1 \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchaudio==2.8.0 \
    && pip install --no-cache-dir -r backend/requirements.txt
RUN pip install --no-cache-dir onnx==1.20.1 onnxruntime==1.20.1
COPY backend/*.py backend/
COPY frontend/src/i18n/languages.json frontend/src/i18n/groceryAliases.json frontend/src/i18n/groceryLabels.json frontend/src/i18n/
COPY --from=frontend-build /app/frontend/dist frontend/dist/
RUN mkdir /data
EXPOSE 8080
CMD ["python", "backend/app.py"]
