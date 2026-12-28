FROM node:24-alpine AS client
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-stream.txt
COPY verdict/ verdict/
COPY --from=client /frontend/dist frontend/dist/
USER 10001
CMD ["python","-m","uvicorn","verdict.api:app","--host","0.0.0.0"]
