FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV QT_QPA_PLATFORM=offscreen OPENCV_IO_ENABLE_JASPER=0
WORKDIR /service
RUN apt-get update \
	&& apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 \
	&& rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt /tmp/requirements.txt
COPY ai_engine/requirements.txt /tmp/ai_requirements.txt
RUN pip install --timeout 120 --retries 10 --no-cache-dir -r /tmp/requirements.txt
RUN pip install --timeout 120 --retries 10 --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.4" "torchvision>=0.19"
RUN grep -vE '^(torch|torchvision|opencv-python(-headless)?)([<=>~!]|$)' /tmp/ai_requirements.txt > /tmp/ai_runtime_requirements.txt \
	&& pip install --timeout 120 --retries 10 --no-cache-dir -r /tmp/ai_runtime_requirements.txt \
	&& (pip uninstall -y opencv-python opencv-python-headless opencv-contrib-python || true) \
	&& pip install --timeout 120 --retries 10 --no-cache-dir --no-deps --force-reinstall "opencv-python-headless>=4.10" \
	&& python -c "import cv2, torch, ultralytics; print('ok', cv2.__version__, torch.__version__, ultralytics.__version__)"
COPY backend/app /service/backend/app
COPY backend/alembic.ini /service/backend/alembic.ini
COPY backend/migrations /service/backend/migrations
COPY config/repair_prices.json /service/config/repair_prices.json
WORKDIR /service/backend
ENV AUTOINSPECT_STORAGE=/service/storage MODEL_WEIGHTS=/service/models/best.pt FRONTEND_ORIGIN=http://localhost:5173
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
