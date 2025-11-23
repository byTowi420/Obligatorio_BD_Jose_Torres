# Imagen del backend Flask
FROM python:3.11-slim

WORKDIR /app

# Evita bytecode y asegura flush de logs
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Instalo dependencias
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copio el código
COPY . .

# Variables por defecto; pueden ser sobreescritas en docker-compose
ENV FLASK_APP=app.py \
    FLASK_ENV=production \
    MYSQL_HOST=mysql \
    MYSQL_PORT=3306

EXPOSE 5000

CMD ["flask", "run", "--host=0.0.0.0", "--port=5000"]
