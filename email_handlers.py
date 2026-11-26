import asyncio
import logging
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from email_service import EmailSubscriptions, send_email, smtp_ready

log = logging.getLogger(__name__)
subscriptions = EmailSubscriptions()


async def email_cmd(update, context):
    if update.effective_chat.type != 'private':
        await update.message.reply_text('Управляйте почтовой подпиской в личном чате с ботом.')
        return
    uid = update.effective_user.id
    if not context.args:
        row = subscriptions.get(uid)
        status = f"{row['address']} — {'включена' if row['enabled'] else 'выключена'}" if row and row['address'] else 'не подключена'
        keyboard=InlineKeyboardMarkup([
            [InlineKeyboardButton('Указать / изменить адрес',callback_data='email:add')],
            [InlineKeyboardButton('Включить письма',callback_data='email:on'),InlineKeyboardButton('Выключить письма',callback_data='email:off')],
            [InlineKeyboardButton('Удалить адрес',callback_data='email:forget')]])
        await update.message.reply_text(f'Почта: {status}\n\nНастройте подписку кнопками ниже. Время напоминания: /notify 15. Telegram управляется отдельно.',reply_markup=keyboard)
        return False
    if not smtp_ready():
        await update.message.reply_text('Отправка почты пока не настроена администратором.')
        return
    try:
        code = subscriptions.request(uid, ' '.join(context.args))
        row = subscriptions.get(uid)
        await asyncio.to_thread(send_email, row['pending'], 'Подтверждение подписки на расписание',
            f'Код: {code}\n\nВведите в личном чате бота: /email_confirm {code}\nКод действует 10 минут.\nЕсли вы не запрашивали подписку, проигнорируйте письмо.\nПосле подтверждения вы будете получать напоминания о парах. Отключение: /email_off.')
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return
    except Exception:
        log.warning('Ошибка отправки кода пользователю %s', uid)
        await update.message.reply_text('Не удалось отправить письмо. Проверьте адрес и повторите через минуту.')
        return
    await update.message.reply_text('Код отправлен на почту. Введите /email_confirm код в течение 10 минут. Проверьте также папку «Спам».')
    return True


async def email_confirm(update, context):
    if update.effective_chat.type != 'private':
        await update.message.reply_text('Подтверждайте адрес в личном чате с ботом.')
        return
    try:
        subscriptions.confirm(update.effective_user.id, ' '.join(context.args))
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return
    await update.message.reply_text('Подписка подтверждена! Укажите группу через /group, если ещё не выбрали. Напоминания на почту включены. Отключить: /email_off.')
    return True


async def email_switch(update, context):
    if update.effective_chat.type != 'private':
        await update.message.reply_text('Откройте личный чат с ботом.')
        return
    cmd = update.message.text.split()[0].split('@')[0]
    if cmd == '/email_forget':
        subscriptions.forget(update.effective_user.id)
        await update.message.reply_text('Адрес и ожидающее подтверждение удалены.')
        return
    enabled = cmd == '/email_on'
    try:
        subscriptions.set_enabled(update.effective_user.id, enabled)
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return
    await update.message.reply_text('Напоминания на почту ' + ('включены.' if enabled else 'выключены.'))
