MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "access_denied": "Sorry, this bot is private.",
        "admin_only": "⛔ This command is available to admins only.",
        "parse_error": "Nothing was saved. Format: 'item account amount [comment]', several items separated by commas, e.g. 'coffee cash 15, bus card 6'",
        "voice_not_supported": "🎙 Voice messages aren't supported. Please send the expense as text, e.g. 'coffee cash 15'.",
        "item_parse_error": "❌ Error in '{original}': check format.",
        "account_not_found": "❌ Account '{alias}' not found for '{original}'",
        "expense_saved": "✅ {item} ({amount}) saved to account {account}. [{cat_status}]",
        "category_found": "Category found",
        "category_not_found": "⚠️ Category not found",
        "database_error": "An error occurred while saving to the database.",
        "total_saved": "💰 Total saved: {amount}",
        "edit_records_button": "⚙️ Edit Records",
        "close_menu": "🔙 Close Menu",
        "cancel": "🔙 Cancel",
        "change_category": "🏷 Change Category",
        "delete": "❌ Delete",
        "record_deleted": "🗑 Record deleted!",
        "unexpected_error_alert": "An error occurred",
        "history_empty": "Transaction history is empty.",
        "history_header": "📊 Last 10 transactions:",
        "category_scope_one": "This purchase only",
        "category_scope_shop": "The whole shop",
        "category_saved_one": "✅ Category changed for this purchase only.",
        "category_saved_shop": "✅ Category changed. New purchases from this shop will get it too.",
        "category_saved_shop_by_amount": "✅ Category changed. This shop also has rules by amount, and they come first for new purchases.",
        "import_invalid_extension": "Please send an Excel or CSV file (.xls, .xlsx, .csv)",
        "statement_off": "Statement upload is not set up: the S3 bucket is not configured.",
        "statement_ask_bank": "Which bank is this statement from?",
        "statement_ask_month": "{bank}: which month is it? The file replaces the one already stored for that month.",
        "statement_ask_year": "{bank}: which year is it? The file replaces everything stored for that year, so it must cover the whole year.",
        "statement_ask_card": "Which card is it?",
        "statement_no_cards": "No card numbers are set up. Put the card number at the start of the file name, e.g. 1111_12_2026.xlsx, and send it again.",
        "statement_file_gone": "I can't find the file any more. Please send it again.",
        "statement_failed": "❌ The file was not sent. Please send it again.",
        "statement_sent": "✅ {bank}: sent as {name}. The operations will be in the database in a minute or two.",
        "backup_caption": "Household settings. Full copies of the data are made every night and kept in S3: 3 daily and 2 weekly.",
        "backup_failed": "❌ The export failed. Please try again later."
    },
    "ru": {
        "access_denied": "Извините, этот бот приватный и работает только для моей семьи.",
        "admin_only": "⛔ Эта команда доступна только администраторам.",
        "parse_error": "Ничего не сохранено. Формат: 'товар счёт сумма [комментарий]', несколько через запятую, например 'кофе нал 15, автобус карта 6'",
        "voice_not_supported": "🎙 Голосовые сообщения не поддерживаются. Отправьте трату текстом, например 'кофе нал 15'.",
        "item_parse_error": "❌ Ошибка в '{original}': проверьте формат.",
        "account_not_found": "❌ Не найден счет для '{alias}' в '{original}'",
        "expense_saved": "✅ {item} ({amount}) сохранен на счет {account}. [{cat_status}]",
        "category_found": "Категория найдена",
        "category_not_found": "⚠️ Категория не найдена",
        "database_error": "Произошла ошибка при сохранении в базу данных.",
        "total_saved": "💰 Итого сохранено: {amount}",
        "edit_records_button": "⚙️ Редактировать записи",
        "close_menu": "🔙 Закрыть меню",
        "cancel": "🔙 Отмена",
        "change_category": "🏷 Изменить категорию",
        "delete": "❌ Удалить",
        "record_deleted": "🗑 Запись удалена!",
        "unexpected_error_alert": "Произошла ошибка",
        "history_empty": "История транзакций пуста.",
        "history_header": "📊 Последние 10 транзакций:",
        "category_scope_one": "Только эта покупка",
        "category_scope_shop": "Весь магазин",
        "category_saved_one": "✅ Категория изменена только у этой покупки.",
        "category_saved_shop": "✅ Категория изменена. Новые покупки в этом магазине тоже её получат.",
        "category_saved_shop_by_amount": "✅ Категория изменена. Но у этого магазина есть правила по сумме, для новых покупок они главнее.",
        "import_invalid_extension": "Пожалуйста, пришлите файл в формате Excel или CSV (.xls, .xlsx, .csv)",
        "statement_off": "Загрузка выписок не настроена: не указан бакет S3.",
        "statement_ask_bank": "Из какого банка эта выписка?",
        "statement_ask_month": "{bank}: за какой месяц? Файл заменит уже загруженный за этот месяц.",
        "statement_ask_year": "{bank}: за какой год? Файл заменит всё, что загружено за этот год, поэтому в нём должен быть весь год.",
        "statement_ask_card": "Какая это карта?",
        "statement_no_cards": "Номера карт не настроены. Поставьте номер карты в начало имени файла, например 1111_12_2026.xlsx, и отправьте снова.",
        "statement_file_gone": "Не могу найти этот файл. Отправьте его ещё раз.",
        "statement_failed": "❌ Файл не отправлен. Пришлите его ещё раз.",
        "statement_sent": "✅ {bank}: отправлено как {name}. Операции появятся в базе через минуту-две.",
        "backup_caption": "Настройки семьи. Полные копии данных делаются каждую ночь и хранятся в S3: 3 ежедневные и 2 еженедельные.",
        "backup_failed": "❌ Не удалось сделать выгрузку. Попробуйте позже."
    }
}

def get_text(key: str, lang_code: str | None = "ru", **kwargs: str) -> str:
    """
    Retrieve translated text by key.
    Fallback to English if language is not supported.
    """
    if not lang_code:
        lang_code = "en"
    lang: str = lang_code if lang_code in MESSAGES else "en"
    text: str = MESSAGES[lang].get(key, f"Missing text for {key}")
    if kwargs:
        return text.format(**kwargs)
    return text
