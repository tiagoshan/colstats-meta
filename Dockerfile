FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 1000 app
COPY colstats ./colstats
ENV PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
# init-db crea esquema y tablas antes de arrancar (así /health no falla en la primera vez).
CMD ["sh", "-c", "python -m colstats.etl.pipeline init-db && exec gunicorn --workers 2 --timeout 60 -b 0.0.0.0:8000 'colstats.web:create_app()'"]
