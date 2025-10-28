#!/bin/bash

echo "🧹 Очистка Docker контейнеров и образов..."

# Останавливаем и удаляем контейнеры
docker-compose down

# Удаляем образы
docker rmi elbrusvpnv4_app:latest 2>/dev/null || true
docker rmi elbrusvpnv4_mysql:latest 2>/dev/null || true

# Очищаем неиспользуемые образы
docker image prune -f

# Очищаем неиспользуемые тома (осторожно!)
read -p "Удалить тома с данными? (y/N): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    docker volume rm elbrusvpnv4_mysql_data 2>/dev/null || true
    docker volume rm elbrusvpnv4_app_logs 2>/dev/null || true
    docker volume rm elbrusvpnv4_tg_api_data 2>/dev/null || true
    echo "🗑️ Тома удалены"
else
    echo "📦 Тома сохранены"
fi

echo "🔨 Пересборка проекта..."

# Собираем проект заново
docker-compose up --build -d

echo "✅ Пересборка завершена!"
echo "📊 Статус контейнеров:"
docker-compose ps

echo "📋 Логи приложения:"
docker-compose logs -f app 