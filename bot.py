import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
import sqlite3

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Конфигурация
BOT_TOKEN = '8550203300:AAGpJG_-l-QeVNWP8p1RHe7yuGtxWt1Lg5o'  # Замените на токен вашего бота
STAR_REWARD_PER_REFERRAL = 3  # 3 звезды за каждого реферала
WITHDRAW_OPTIONS = [15, 25, 50, 100]

def init_db():
    """Инициализация базы данных"""
    with sqlite3.connect('stars_bot.db') as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER DEFAULT 0,
                referral_link TEXT,
                referred_by INTEGER,
                total_referrals INTEGER DEFAULT 0
            )
        ''')
        conn.commit()

def get_user(user_id: int) -> tuple | None:
    """Получение данных пользователя"""
    with sqlite3.connect('stars_bot.db') as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        return cursor.fetchone()

def create_user(user_id: int, referral_link: str, referred_by: int | None = None):
    """Создание нового пользователя"""
    with sqlite3.connect('stars_bot.db') as conn:
        cursor = conn.cursor()
        cursor.execute(
            'INSERT OR IGNORE INTO users (user_id, referral_link, referred_by) VALUES (?, ?, ?)',
            (user_id, referral_link, referred_by)
        )
        conn.commit()

def update_balance(user_id: int, amount: int):
    """Обновление баланса пользователя"""
    with sqlite3.connect('stars_bot.db') as conn:
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE users SET balance = balance + ? WHERE user_id = ?',
            (amount, user_id)
        )
        conn.commit()

def increment_referrals(user_id: int):
    """Увеличение количества рефералов"""
    with sqlite3.connect('stars_bot.db') as conn:
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE users SET total_referrals = total_referrals + 1 WHERE user_id = ?',
            (user_id,)
        )
        conn.commit()

def get_balance(user_id: int) -> int:
    """Получение текущего баланса"""
    user = get_user(user_id)
    return user[1] if user else 0

def get_total_referrals_count(user_id: int) -> int:
    """Получение количества приглашённых пользователей для конкретного пользователя"""
    with sqlite3.connect('stars_bot.db') as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT total_referrals FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        return result[0] if result else 0

def generate_referral_link(user_id: int) -> str:
    """Генерация реферальной ссылки"""
    return f"https://t.me/@maniaearnstars_bot?start=ref{user_id}"

async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отображение главного меню"""
    user_id = update.effective_user.id
    user = get_user(user_id)

    if not user:
        referral_code = context.args[0] if context.args else None
        referred_by = int(referral_code[3:]) if referral_code and referral_code.startswith('ref') else None

        create_user(user_id, generate_referral_link(user_id), referred_by)

        if referred_by:
            update_balance(referred_by, STAR_REWARD_PER_REFERRAL)
            increment_referrals(referred_by)
            await context.bot.send_message(
                chat_id=referred_by,
                text=f"🎉 Ваш реферал присоединился! Вы получили {STAR_REWARD_PER_REFERRAL} звёзд!"
            )

    balance = get_balance(user_id)
    keyboard = [
        [InlineKeyboardButton("👁️ Баланс", callback_data="balance")],
        [InlineKeyboardButton("🔗 Реферальная ссылка", callback_data="referral")],
        [InlineKeyboardButton("💸 Вывод звёзд", callback_data="withdraw")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)


    text = (
        f"⭐ Ваш баланс: {balance} звёзд\n\n"
        "Добро пожаловать в бот для заработка звёзд!\n\n"
        "Используйте меню ниже для навигации:"
    )

    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup)
    else:
        await update.message.reply_text(text, reply_markup=reply_markup)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик нажатий на кнопки"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    match query.data:
        case "balance":
            balance = get_balance(user_id)
            await query.edit_message_text(f"⭐ Ваш текущий баланс: {balance} звёзд")

        case "referral":
            referral_link = generate_referral_link(user_id)
            referrals_count = get_total_referrals_count(user_id)

            await query.edit_message_text(
                f"🔗 Ваша реферальная ссылка:\n{referral_link}\n\n"
                f"Приглашайте друзей и получайте {STAR_REWARD_PER_REFERRAL} звёзд за каждого!\n"
                f"Всего приглашено: {referrals_count} человек"
            )

        case "withdraw":
            balance = get_balance(user_id)
            keyboard = []
            for amount in WITHDRAW_OPTIONS:
                if amount <= balance:
                    keyboard.append([InlineKeyboardButton(f"{amount} звёзд", callback_data=f"withdraw_{amount}")])
            if not keyboard:
                keyboard = [[InlineKeyboardButton("❌ Недостаточно звёзд", callback_data="no_action")]]
            keyboard.append([InlineKeyboardButton("↩️ Назад", callback_data="back_to_menu")])
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text("Выберите сумму для вывода:", reply_markup=reply_markup)

        case data if data.startswith("withdraw_"):
            amount = int(data.split("_")[1])
            balance = get_balance(user_id)

            if amount <= balance:
                update_balance(user_id, -amount)
                new_balance = get_balance(user_id)
                await query.edit_message_text(
                    f"✅ Звёзды успешно выведены!\n"
            f"Выведено: {amount} звёзд\n"
            f"Новый баланс: {new_balance} звёзд\n\n"
            f"Ожидайте обработки вывода..."
                )
            else:
                await query.answer("❌ Недостаточно звёзд на балансе!", show_alert=True)

        case "back_to_menu":
            await show_main_menu(update, context)

        case "no_action":
            # Пустое действие для неактивных кнопок
            pass

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    logger.info(f"Получен /start от пользователя {update.effective_user.id}")
    await show_main_menu(update, context)

def main():
    """Основная функция запуска бота"""
    try:
        init_db()
        application = Application.builder().token(BOT_TOKEN ).build()

        # Добавляем обработчики
        application.add_handler(CommandHandler("start", start_command))
        application.add_handler(CallbackQueryHandler(button_handler))

        logger.info("Бот запущен и ожидает команд...")
        application.run_polling(
            drop_pending_updates=True,
            allowed_updates=Update.ALL_TYPES
        )
    except Exception as e:
        logger.critical(f"Критическая ошибка при запуске бота: {e}")
        raise

if __name__ == '__main__':
    main()
