from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


main_menu_keyboard = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="Сессии"), KeyboardButton(text="Тех поддержка")]],
    resize_keyboard=True
)

# Клавиатура для выбора темы обращения (InlineKeyboardMarkup)
theme_appeal = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="🔧 Техническая поддержка", callback_data="theme:technical")],
        [InlineKeyboardButton(text="💰 Оплата", callback_data="theme:payment")],
        [InlineKeyboardButton(text="📱 Приложение", callback_data="theme:app")],
        [InlineKeyboardButton(text="❓ Другое", callback_data="theme:other")]
    ]
)

# Клавиатура для стартового меню (InlineKeyboardMarkup)
welcome_inline_keyboard = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text='Создать обращение', callback_data='make_appeal')],
        [InlineKeyboardButton(text='История обращений', callback_data='Hist_appeal')],
        [InlineKeyboardButton(text='FAQ', url='https://telegra.ph/VPN-Elbrus---FAQ-08-04'), InlineKeyboardButton(text='Наш сайт', url='https://elbrusvpn.pro')]
    ]
)