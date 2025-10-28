# PowerShell скрипт для пересборки Docker проекта

Write-Host "🧹 Очистка Docker контейнеров и образов..." -ForegroundColor Green

# Останавливаем и удаляем контейнеры
docker-compose down

# Удаляем образы
docker rmi elbrusvpnv4_app:latest 2>$null
docker rmi elbrusvpnv4_mysql:latest 2>$null

# Очищаем неиспользуемые образы
docker image prune -f

# Очищаем неиспользуемые тома (осторожно!)
$removeVolumes = Read-Host "Удалить тома с данными? (y/N)"
if ($removeVolumes -eq "y" -or $removeVolumes -eq "Y") {
    docker volume rm elbrusvpnv4_mysql_data 2>$null
    docker volume rm elbrusvpnv4_app_logs 2>$null
    docker volume rm elbrusvpnv4_tg_api_data 2>$null
    Write-Host "🗑️ Тома удалены" -ForegroundColor Yellow
} else {
    Write-Host "📦 Тома сохранены" -ForegroundColor Cyan
}

Write-Host "🔨 Пересборка проекта..." -ForegroundColor Green

# Собираем проект заново
docker-compose up --build -d

Write-Host "✅ Пересборка завершена!" -ForegroundColor Green
Write-Host "📊 Статус контейнеров:" -ForegroundColor Cyan
docker-compose ps

Write-Host "📋 Логи приложения:" -ForegroundColor Cyan
docker-compose logs -f app 