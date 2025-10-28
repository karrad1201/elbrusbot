#!/usr/bin/env python3
import argparse
import subprocess
import sys
import time
import os
from pathlib import Path
import tempfile
import shutil
import textwrap
import logging

# Создаем парсер аргументов
parser = argparse.ArgumentParser(description="CLI для управления Docker-контейнерами ElbrusVPN")
subparsers = parser.add_subparsers(dest="command", help="Команды")

# Команда up
up_parser = subparsers.add_parser("up", help="Запустить контейнеры")
up_parser.add_argument("-b", "--build", action="store_true", help="Пересобрать контейнеры")

# Команда down
subparsers.add_parser("down", help="Остановить контейнеры")

# Команда restart
restart_parser = subparsers.add_parser("restart", help="Перезапустить контейнеры")
restart_parser.add_argument("-b", "--build", action="store_true", help="Пересобрать контейнеры")

# Команда logs
logs_parser = subparsers.add_parser("logs", help="Показать логи")
logs_parser.add_argument("-f", "--follow", action="store_true", help="Следовать за логами")

# Команда ps
subparsers.add_parser("ps", help="Показать статус контейнеров")

# Команда add-admin
add_admin_parser = subparsers.add_parser("add-admin", help="Добавить нового администратора")
add_admin_parser.add_argument("user_id", type=int, help="Telegram ID нового администратора")
add_admin_parser.add_argument("name", type=str, help="Имя нового администратора")

# Команда list-admins
list_admins_parser = subparsers.add_parser("list-admins", help="Показать список всех администраторов")

# Команда delete-admin
delete_admin_parser = subparsers.add_parser("delete-admin", help="Удалить администратора по Telegram ID")
delete_admin_parser.add_argument("user_id", type=int, help="Telegram ID администратора для удаления")

# Команда reset-cooldown
reset_cooldown_parser = subparsers.add_parser("reset-cooldown", help="Обнулить кулдаун обращения для пользователя")
reset_cooldown_parser.add_argument("user_id", type=int, help="Telegram ID пользователя")

# Устанавливаем кодировку для Windows
if sys.platform == 'win32':
    os.system('chcp 65001 > nul')  # Устанавливаем UTF-8
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

def print_logo():
    """Выводит логотип ELBRUS"""
    logo_path = Path(__file__).parent / "docker" / "logo.txt"
    try:
        with open(logo_path, 'r', encoding='utf-8') as f:
            print("\033[92m" + f.read() + "\033[0m")  # Зеленый цвет
    except FileNotFoundError:
        print("ELBRUS VPN")

def print_welcome():
    """Выводит приветственное сообщение"""
    print("\nДобро пожаловать в CLI для управления Docker-контейнерами ElbrusVPN!")
    print("Используйте следующие команды для управления контейнерами:\n")
    print("  up [-b]     - Запустить контейнеры (с опцией -b для пересборки)")
    print("  down        - Остановить контейнеры")
    print("  restart [-b] - Перезапустить контейнеры (с опцией -b для пересборки)")
    print("  logs [-f]   - Показать логи (с опцией -f для отслеживания)")
    print("  ps          - Показать статус контейнеров\n")
    print("  add-admin <user_id> <name> - Добавить нового администратора")
    print("  list-admins - Показать список всех администраторов")
    print("  delete-admin <user_id> - Удалить администратора по Telegram ID")
    print("  reset-cooldown <user_id> - Обнулить кулдаун обращения для пользователя\n")

def run_command(command, stream_output=False):
    """Выполняет команду и выводит результат"""
    try:
        # Используем кодировку UTF-8 для вывода
        startupinfo = None
        if sys.platform == 'win32':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        if stream_output:
            # Для потокового вывода (logs -f)
            process = subprocess.Popen(
                command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='replace',
                bufsize=1,
                universal_newlines=True,
                startupinfo=startupinfo
            )

            try:
                while True:
                    output = process.stdout.readline()
                    if output == '' and process.poll() is not None:
                        break
                    if output:
                        print(output.strip())
                
                # Проверяем stderr
                while True:
                    error = process.stderr.readline()
                    if error == '' and process.poll() is not None:
                        break
                    if error:
                        print(error.strip(), file=sys.stderr)

                return process.poll() == 0
            except KeyboardInterrupt:
                process.terminate()
                print("\nОстановка просмотра логов...")
                return True
        else:
            # Для обычных команд
            process = subprocess.Popen(
                command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='replace',
                startupinfo=startupinfo
            )
            
            stdout, stderr = process.communicate()
            
            if stdout:
                print(stdout)
            if stderr:
                print(stderr, file=sys.stderr)
                
            return process.returncode == 0
    except Exception as e:
        print(f"Ошибка при выполнении команды: {str(e)}", file=sys.stderr)
        return False

def docker_compose(command, stream_output=False):
    """Выполняет docker-compose команду"""
    docker_dir = Path(__file__).parent / "docker"
    env_file = Path(__file__).parent / ".env"
    return run_command(f"docker-compose --env-file {env_file} -f {docker_dir}/docker-compose.yml {command}", stream_output)

def run_docker_compose():
    """Запускает docker-compose с правильными переменными окружения"""
    try:
        # Получаем абсолютный путь к текущей директории
        current_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Путь к docker-compose.yml
        compose_file = os.path.join(current_dir, 'docker', 'docker-compose.yml')
        
        # Запускаем docker-compose
        subprocess.run(['docker-compose', '-f', compose_file, 'up', '-d'], check=True)
        print("Сервисы успешно запущены")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при запуске сервисов: {e}")
        sys.exit(1)

def stop_docker_compose():
    """Останавливает docker-compose"""
    try:
        current_dir = os.path.dirname(os.path.abspath(__file__))
        compose_file = os.path.join(current_dir, 'docker', 'docker-compose.yml')
        subprocess.run(['docker-compose', '-f', compose_file, 'down'], check=True)
        print("Сервисы успешно остановлены")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при остановке сервисов: {e}")
        sys.exit(1)

def rebuild_docker_compose():
    """Пересобирает и запускает docker-compose"""
    try:
        current_dir = os.path.dirname(os.path.abspath(__file__))
        compose_file = os.path.join(current_dir, 'docker', 'docker-compose.yml')
        subprocess.run(['docker-compose', '-f', compose_file, 'up', '-d', '--build'], check=True)
        print("Сервисы успешно пересобраны и запущены")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при пересборке сервисов: {e}")
        sys.exit(1)

def add_admin(user_id: int, name: str):
    """Добавляет нового админа через Docker CLI"""
    try:
        script_content = textwrap.dedent(f"""
            import sys
            import os
            sys.path.append('/app/src')
            from infrastructure.repository.db import DB_run
            import asyncio

            async def add_admin_to_db():
                db = await DB_run()
                try:
                    await db.new_agent({user_id}, "{name}")
                    await db.curate_admin(4, "admin")
                    print(f"Администратор {name} (ID: {user_id}) успешно добавлен")
                except Exception as e:
                    print(f"Ошибка при добавлении администратора: {{e}}")
                finally:
                    await db.shutdown()

            if __name__ == "__main__":
                asyncio.run(add_admin_to_db())
        """)

        # Запускаем скрипт в контейнере с правами root, передавая его содержимое через stdin
        exec_command = ["docker", "exec", "-i", "-u", "root", "-w", "/app/src", "elbrus_vpn_server", "python", "-"]
        process = subprocess.Popen(exec_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
        stdout, stderr = process.communicate(input=script_content)

        if stdout:
            print(stdout)
        if stderr:
            print(stderr, file=sys.stderr)

        if process.returncode != 0:
            raise Exception("Ошибка при выполнении скрипта в контейнере")

    except Exception as e:
        print(f"Ошибка при добавлении админа: {str(e)}")
        sys.exit(1)

def reset_cooldown(user_id: int):
    """Сбрасывает кулдаун для пользователя через Docker CLI"""
    try:
        script_content = textwrap.dedent(f'''# -*- coding: utf-8 -*-\nimport sys\nimport asyncio\nfrom infrastructure.repository.db import Database\n\nasync def main():\n    db = Database()\n    await db.ensure_connection()\n    result = await db.reset_user_appeal_cooldown({user_id})\n    if result:\n        print(f"Cooldown for user {user_id} successfully reset")\n    else:\n        print(f"Error resetting cooldown for user {user_id}")\n    await db.shutdown()\n\nif __name__ == "__main__":\n    asyncio.run(main())\n''')

        # Запускаем скрипт в контейнере с правами root, передавая его содержимое через stdin
        exec_command = ["docker", "exec", "-i", "-u", "root", "-w", "/app/src", "elbrus_vpn_server", "python", "-"]
        process = subprocess.Popen(exec_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
        stdout, stderr = process.communicate(input=script_content)

        if stdout:
            print(stdout)
        if stderr:
            print(stderr, file=sys.stderr)

        if process.returncode != 0:
            raise Exception("Ошибка при выполнении скрипта в контейнере")

    except Exception as e:
        print(f"Неожиданная ошибка: {e}")
        sys.exit(1)

def list_admins():
    """Показывает список всех администраторов через Docker CLI"""
    try:
        script_content = textwrap.dedent(f"""
            # -*- coding: utf-8 -*-\nimport sys\nimport asyncio\nfrom infrastructure.repository.db import Database\n\nasync def main():\n    db = Database()\n    await db.ensure_connection()\n    admins = await db.get_admins(role='all')\n    if admins:\n        print(\"--- Admin List ---\")\n        for admin in admins:\n            print(f\"ID: {{admin['id']}}, User ID: {{admin['user_id']}}, Name: {{admin['name']}}, Role: {{admin['role']}}, Show Appeals: {{bool(admin['show_appeals'])}}\")\n        print(\"------------------\")\n    else:\n        print(\"No admins found.\")\n    await db.shutdown()\n\nif __name__ == \"__main__\":\n    asyncio.run(main())\n        """)

        # Запускаем скрипт в контейнере с правами root, передавая его содержимое через stdin
        exec_command = ["docker", "exec", "-i", "-u", "root", "-w", "/app/src", "elbrus_vpn_server", "python", "-"]
        process = subprocess.Popen(exec_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
        stdout, stderr = process.communicate(input=script_content)

        if stdout:
            print(stdout)
        if stderr:
            print(stderr, file=sys.stderr)

        if process.returncode != 0:
            raise Exception("Ошибка при выполнении скрипта в контейнере")

    except Exception as e:
        print(f"Неожиданная ошибка: {e}")
        sys.exit(1)

def delete_admin(user_id: int):
    """Удаляет администратора по Telegram ID через Docker CLI"""
    try:
        script_content = textwrap.dedent(f"""
            # -*- coding: utf-8 -*-
            import sys
            import asyncio
            from infrastructure.repository.db import Database
            import logging
            import os

            # Настраиваем простой логгер для временного скрипта
            logging.basicConfig(level=logging.INFO,
                                format='%(asctime)s - %(levelname)s - %(message)s',
                                handlers=[logging.StreamHandler(sys.stdout)])

            async def main():
                user_id_val = {user_id}

                logging.info(f"Попытка удалить администратора с user_id: {{user_id_val}}")

                db = Database()
                await db.ensure_connection()

                admin_data = await db.get_admin_by_user_id(user_id_val)
                logging.info(f"Полученные admin_data: {{admin_data}}")

                if not admin_data or 'id' not in admin_data:
                    print(f"Ошибка: Админ с user_id {{user_id_val}} не найден.")
                    await db.shutdown()
                    sys.exit(1)

                admin_db_id = admin_data['id']
                logging.info(f"Извлеченный admin_db_id: {{admin_db_id}}")

                result = await db.curate_admin(admin_db_id, 'ban')
                if result:
                    print(f"Admin {{user_id_val}} успешно удален (ID в БД: {{admin_db_id}}).")
                else:
                    print(f"Ошибка при удалении админа {{user_id_val}} (ID в БД: {{admin_db_id}}).")
                await db.shutdown()

            if __name__ == "__main__":
                asyncio.run(main())
        """)

        # Запускаем скрипт в контейнере с правами root, передавая его содержимое через stdin
        exec_command = ["docker", "exec", "-i", "-u", "root", "-w", "/app/src", "elbrus_vpn_server", "python", "-"]
        process = subprocess.Popen(exec_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
        stdout, stderr = process.communicate(input=script_content)

        if stdout:
            print(stdout)
        if stderr:
            print(stderr, file=sys.stderr)

        if process.returncode != 0:
            raise Exception("Ошибка при выполнении скрипта в контейнере")

    except Exception as e:
        print(f"Неожиданная ошибка: {e}")
        sys.exit(1)

def main():
    # Выводим логотип и приветствие
    print_logo()
    print_welcome()
    
    # Если нет аргументов, показываем справку и ждем ввода
    if len(sys.argv) == 1:
        print("Введите команду (или 'help' для справки):")
        while True:
            try:
                command = input("> ").strip()
                if command.lower() in ['exit', 'quit', 'q']:
                    break
                elif command.lower() == 'help':
                    print_welcome()
                else:
                    sys.argv = [sys.argv[0]] + command.split()
                    args = parser.parse_args()
                    execute_command(args)
            except KeyboardInterrupt:
                print("\nДо свидания!")
                break
            except Exception as e:
                print(f"Ошибка: {e}")
    else:
        try:
            args = parser.parse_args()
            execute_command(args)
        except Exception as e:
            print(f"Ошибка: {e}")
            parser.print_help()

def execute_command(args):
    """Выполняет команду на основе аргументов"""
    if not args or not args.command:
        parser.print_help()
        return

    if args.command == "up":
        command = "up -d"
        if args.build:
            command += " --build"
        docker_compose(command)
    elif args.command == "down":
        docker_compose("down")
    elif args.command == "restart":
        docker_compose("down")
        command = "up -d"
        if args.build:
            command += " --build"
        docker_compose(command)
    elif args.command == "logs":
        command = "logs"
        if args.follow:
            command += " -f"
            docker_compose(command, stream_output=True)
        else:
            docker_compose(command)
    elif args.command == "ps":
        docker_compose("ps")
    elif args.command == "add-admin":
        if not hasattr(args, 'user_id') or not hasattr(args, 'name'):
            print("Ошибка: не указаны user_id или name")
            parser.print_help()
            return

        add_admin(args.user_id, args.name)
    elif args.command == "list-admins":
        list_admins()
    elif args.command == "delete-admin":
        if not hasattr(args, 'user_id'):
            print("Ошибка: не указан user_id")
            parser.print_help()
            return

        delete_admin(args.user_id)
    elif args.command == "reset-cooldown":
        if not hasattr(args, 'user_id'):
            print("Ошибка: не указан user_id")
            parser.print_help()
            return

        reset_cooldown(args.user_id)
    else:
        parser.print_help()

if __name__ == "__main__":
    main() 