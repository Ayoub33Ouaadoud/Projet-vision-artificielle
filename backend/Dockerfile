FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /service
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY backend/app /service/backend/app
WORKDIR /service/backend
ENV AUTOINSPECT_STORAGE=/service/storage MODEL_WEIGHTS=/service/models/best.pt FRONTEND_ORIGIN=http://localhost:5173
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
