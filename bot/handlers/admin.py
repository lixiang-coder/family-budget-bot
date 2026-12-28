import logging
from datetime import datetime
from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers.common import check_access
from bot.services.backup import export_household_to_yaml
from db import pool, transactions, users
from bot.texts import get_text
from telegram import InlineKeyboardMarkup, InlineKeyboardButton

logger = logging.getLogger(__name__)

async def backup_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles the /backup command: sends the household export (YAML).
    Full copies of the data are made every night by maintenance/backup.py.
    """
    if not await check_access(update):
        return

    lang = update.effective_user.language_code
    # The file has the whole household, so restrict it to admins (fail closed).
    async with pool.connection() as conn:
        user_info = await users.get(conn, update.effective_user.id)
    if not user_info or not user_info.get("is_admin"):
        await update.message.reply_text(get_text("admin_only", lang))
        return

    try:
        household = await export_household_to_yaml()
    except Exception:
        logger.exception("Error exporting the household")
        await update.message.reply_text(get_text("backup_failed", lang))
        return
    await update.message.reply_document(
        document=household.encode(),
        filename=f"household_backup_{datetime.now():%Y%m%d_%H%M%S}.yaml",
        caption=get_text("backup_caption", lang),
    )

async def uncategorized_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Finds and displays all transactions where category_id IS NULL.
    """
    if not await check_access(update):
        return
        
    lang = update.effective_user.language_code or 'ru'
    
    # Let user know we are searching
    message = await update.effective_message.reply_text("🔍 Ищу неразмеченные транзакции..." if lang == 'ru' else "🔍 Searching for uncategorized transactions...")
    
    async with pool.connection() as conn:
        uncategorized = await transactions.list_uncategorized(conn)

    if not uncategorized:
        await message.edit_text(
            "🎉 Все транзакции размечены!" if lang == 'ru' else "🎉 All transactions are categorized!"
        )
        return
        
    await message.delete()
        
    # Group in chunks of 5 to avoid callback_data limits (64 bytes)
    chunk_size = 5
    for i in range(0, len(uncategorized), chunk_size):
        chunk = uncategorized[i:i+chunk_size]
        responses = []
        ids = []
        for tx in chunk:
            ids.append(str(tx['id']))
            amount_fmt = f"{tx['amount']:+.2f} ₪"
            date_fmt = tx['date'].strftime('%d.%m.%y')
            responses.append(f"❓ {tx['description']}: {amount_fmt} ({date_fmt})")
            
        reply_text = "\n".join(responses)
        
        keyboard = [
            [InlineKeyboardButton(get_text("edit_records_button", lang), callback_data=f"edit_main:{','.join(ids)}")]
        ]
        
        await update.effective_message.reply_text(
            reply_text, 
            reply_markup=InlineKeyboardMarkup(keyboard), 
            parse_mode='HTML'
        )
