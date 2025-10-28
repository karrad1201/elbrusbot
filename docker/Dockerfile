# Используем официальный образ Python
FROM python:3.11-slim

# Устанавливаем рабочую директорию
WORKDIR /app

# Устанавливаем зависимости для сборки
RUN apt-get update && apt-get install -y \
    gcc \
    supervisor \
    && rm -rf /var/lib/apt/lists/*

# Копируем файлы зависимостей
COPY requirements.txt .

# Устанавливаем зависимости Python
RUN pip install --no-cache-dir -r requirements.txt

# Создаем пользователя без прав root
RUN useradd -m -u 1000 appuser

# Создаем необходимые директории и настраиваем права ДО копирования кода
RUN mkdir -p /app/logs && \
    mkdir -p /app/static/avatars && \
    chown -R appuser:appuser /app && \
    chmod -R 755 /app/static/avatars
RUN mkdir -p /app/static/avatars && \
    mkdir -p /app/logs && \
    mkdir -p /app/src/data && \
    chown -R appuser:appuser /app && \
    chmod -R 755 /app/static

# Копируем исходный код (только необходимые файлы)
COPY --chown=appuser:appuser src/ ./src/
COPY --chown=appuser:appuser init_db.sql .
COPY --chown=appuser:appuser setup.py .

# Добавляем текущую директорию в PYTHONPATH
ENV PYTHONPATH=/app

# Копируем конфиг supervisor
COPY --chown=appuser:appuser docker/supervisord.conf /app/supervisord.conf

# Переключаемся на непривилегированного пользователя
USER appuser

# Запускаем supervisor
CMD ["supervisord", "-c", "/app/supervisord.conf"]