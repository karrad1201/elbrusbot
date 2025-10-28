from aiogram import types, Router
from aiogram.filters import Command

from src.core.logg_cfg import error, info
from src.data.keyboards.support_keyb import welcome_inline_keyboard


async def setup_message_handlers(router: Router, bot_state) -> None:
    """Настраивает обработчики сообщений"""

    @router.message(Command("stop"))
    async def cmd_stop(message: types.Message) -> None:
        if not bot_state or not bot_state.db:
            await message.answer("Ошибка инициализации бота")
            return

        try:
            user_id = message.from_user.id
            appeal_to_close = await bot_state.get_active_appeal(user_id)
            
            if not appeal_to_close:
                await message.answer("У вас нет активных обращений")
                return

            appeal_id = appeal_to_close[0]
            appeal_data = appeal_to_close[1]

            # Проверяем, не закрыто ли уже обращение
            if appeal_data.get('status') == 'closed':
                await message.answer(f"Обращение #{appeal_id} уже закрыто")
                return

            # Сначала получаем все уведомления, которые нужно обновить
            notifications = await bot_state.db.get_notification_messages(appeal_id)

            # Обновляем статус обращения в БД
            await bot_state.db.update_appeal_status(appeal_id, 'closed')

            # Удаляем из кэша активных обращений
            if str(appeal_id) in bot_state.cache['active_appeals']:
                active_appeals = bot_state.cache['active_appeals'].copy()
                del active_appeals[str(appeal_id)]
                bot_state.cache['active_appeals'] = active_appeals

            # Получаем user_id и username пользователя обращения
            user_id_of_appeal = appeal_data.get('user_id')
            username = None
            if user_id_of_appeal:
                try:
                    user_obj = await bot_state.bot.get_chat(user_id_of_appeal)
                    username = user_obj.username
                except Exception:
                    username = None

            closed_by = "пользователем" if user_id == user_id_of_appeal else f"агентом {message.from_user.full_name}"
            new_text_agents = f"Обращение #{appeal_id} закрыто ({closed_by})\nТема: {appeal_data.get('theme', 'Не указано')}\nОт: {appeal_data.get('name', 'Аноним')}\n🆔 Telegram ID: {user_id_of_appeal}"
            if username:
                new_text_agents += f"\n🔗 Username: @{username}"

            # Обновляем сообщения у всех агентов
            for notification in notifications:
                try:
                    try:
                        await bot_state.bot.edit_message_text(
                            chat_id=notification['user_id'],
                            message_id=notification['message_id'],
                            text=new_text_agents,
                            reply_markup=None
                        )
                    except Exception as e:
                        if "message to edit not found" in str(e).lower():
                            await bot_state.bot.send_message(
                                chat_id=notification['user_id'],
                                text=new_text_agents
                            )
                        else:
                            raise
                    finally:
                        await bot_state.db.delete_message(notification['message_id'])
                except Exception as e:
                    error(f"Не удалось обновить/удалить сообщение уведомления у агента {notification['user_id']}: {str(e)}")

            # Отправляем стикер и сообщение создателю обращения
            creator_id = appeal_data['user_id']
            await bot_state.bot.send_sticker(
                chat_id=creator_id,
                sticker="CAACAgIAAxkBAAEOi4doL6K8A_Nx9YEYh-cAAQQO-9Ui8pIAAkkCAAJWnb0KKpcMnQhTIQ42BA"
            )
            await bot_state.bot.send_message(
                chat_id=creator_id,
                text="Обращение закрыто.\nЕсли остались вопросы - будем рады вам снова!",
                reply_markup=welcome_inline_keyboard
            )

            # Если закрыл пользователь и есть активный админ, отправляем ему уведомление
            if user_id == creator_id and appeal_data.get('agent_id'):
                try:
                    await bot_state.bot.send_message(
                        chat_id=appeal_data['agent_id'],
                        text=f"Пользователь закрыл обращение #{appeal_id}"
                    )
                except Exception as e:
                    error(f"Не удалось отправить уведомление активному админу {appeal_data['agent_id']}: {str(e)}")
            elif user_id != creator_id:  # Если закрыл админ
                await message.answer("Обращение успешно закрыто")
        except Exception as e:
            error(f"Ошибка при закрытии обращения: {str(e)}")
            await message.answer("Произошла ошибка при закрытии обращения")

    @router.message()
    async def forward_message_in_appeal(message: types.Message) -> None:
        """Обработчик личных сообщений для пересылки в обращении"""
        if not bot_state or not bot_state.db:
            await message.answer("Ошибка инициализации бота")
            return

        user_id = message.from_user.id

        # Проверяем бан
        if await bot_state.is_banned(user_id):
            await message.answer("Вы заблокированы и не можете отправлять сообщения")
            return

        # Получаем активное обращение
        appeal_data = await bot_state.get_active_appeal(user_id)
        if not appeal_data:
            return  # Игнорируем сообщение, если нет активного обращения

        appeal_id, appeal = appeal_data
        
        user_id_from = message.from_user.id
        is_agent_sender = await bot_state.db.is_admin_active(user_id_from)
        info(f"Forward message: Sender ID: {user_id_from}, Is agent sender: {is_agent_sender}")
        info(f"Forward message: Appeal data: {appeal}")

        # Определяем получателя сообщения
        if is_agent_sender:
            recipient_id = appeal['user_id']  # Если отправитель - агент, отправляем пользователю
        else:
            # Если отправитель - пользователь, отправляем агенту
            # Получаем user_id агента, используя его внутренний ID
            agent_db_id = appeal.get('agent_id')
            info(f"Forward message: Agent DB ID from appeal: {agent_db_id}")
            agent_info = None
            if agent_db_id:
                agent_info = await bot_state.db.get_admin_by_id(agent_db_id)
            info(f"Forward message: Agent Info from DB: {agent_info}")

            if agent_info and 'user_id' in agent_info:
                recipient_id = agent_info['user_id']
            else:
                await message.answer("Обращение еще не принято агентом или агент не найден.")
                return

        info(f"Forward message: Final Recipient ID: {recipient_id}")
        if not recipient_id:
            await message.answer("Не удалось определить получателя сообщения.")
            return

        try:
            # Обработка текстовых сообщений
            if message.text:
                # Проверяем размер сообщения
                if len(message.text) > 4000:
                    await message.answer("Сообщение слишком длинное. Максимальная длина - 4000 символов")
                    return

                # Отправляем сообщение получателю
                sent_message = await bot_state.bot.send_message(
                    chat_id=recipient_id,
                    text=message.text
                )

                # Сохраняем сообщение в кэше
                await bot_state.add_message_to_cache({
                    'appeal_id': appeal_id,
                    'user_id': user_id,
                    'text': message.text,
                    'message_id': sent_message.message_id
                })

            # Обработка фотографий
            elif message.photo:
                # Проверяем размер фото
                photo = message.photo[-1]  # Берем самое большое фото
                if photo.file_size and photo.file_size > 10 * 1024 * 1024:  # 10MB
                    await message.answer("Фотография слишком большая. Максимальный размер - 10MB")
                    return

                # Отправляем фото получателю
                sent_message = await bot_state.bot.send_photo(
                    chat_id=recipient_id,
                    photo=photo.file_id,
                    caption=message.caption or ''
                )

                # Сохраняем сообщение в кэше
                await bot_state.add_message_to_cache({
                    'appeal_id': appeal_id,
                    'user_id': user_id,
                    'text': message.caption or '[Фото]',
                    'message_id': sent_message.message_id
                })

        except Exception as e:
            error(f"Ошибка при пересылке сообщения от {user_id} к {recipient_id}: {str(e)}")
            await message.answer("Произошла ошибка при отправке сообщения") 