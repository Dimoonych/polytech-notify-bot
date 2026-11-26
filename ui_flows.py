"""Кнопки и пошаговый ввод. Состояние диалога индивидуально для пользователя."""
from types import SimpleNamespace
from telegram import ReplyKeyboardMarkup,InlineKeyboardMarkup,InlineKeyboardButton
from keyboards import MAIN_KEYBOARD
from email_handlers import email_cmd,email_confirm,subscriptions
from notes import note_cmd,notes_cmd,notes,parse_target

CANCEL='↩️ Главное меню'
CANCEL_KEYBOARD=ReplyKeyboardMarkup([[CANCEL]],resize_keyboard=True)
DAY_KEYBOARD=ReplyKeyboardMarkup([['Сегодня','Завтра'],['Пн','Вт','Ср','Чт','Пт'],['Сб','Вс'],[CANCEL]],resize_keyboard=True)


def clear(context):
    for name in ('ui_state','note_target','awaiting_group'):context.user_data.pop(name,None)


async def begin_note(update,context):
    clear(context);context.user_data['ui_state']='note_target'
    await update.message.reply_text('На какой день добавить личную заметку? Выбери день кнопкой или введи дату, например 23.11.2026.',reply_markup=DAY_KEYBOARD)


async def callback(update,context):
    query=update.callback_query
    await query.answer()
    if query.message is None or query.message.chat.type!='private':return
    # Владелец берётся из callback, а не из сообщения, отправленного ботом.
    proxy=SimpleNamespace(message=query.message,effective_user=query.from_user,effective_chat=query.message.chat)
    data=query.data or ''
    if data=='note:add':await begin_note(proxy,context)
    elif data.startswith('note:del:'):
        try:ident=int(data.rsplit(':',1)[1])
        except ValueError:return
        removed=notes.delete(query.from_user.id,ident)
        await query.message.reply_text('Заметка удалена.' if removed else 'У вас нет такой заметки.')
        await notes_cmd(proxy,SimpleNamespace(args=[]))
    elif data=='email:add':
        clear(context);context.user_data['ui_state']='email_address'
        await query.message.reply_text('Напиши полный адрес своей почты. На него придёт код подтверждения.',reply_markup=CANCEL_KEYBOARD)
    elif data in ('email:on','email:off','email:forget'):
        clear(context)
        try:
            if data=='email:forget':subscriptions.forget(query.from_user.id)
            else:subscriptions.set_enabled(query.from_user.id,data=='email:on')
        except ValueError as exc:await query.message.reply_text(str(exc))
        await email_cmd(proxy,SimpleNamespace(args=[]))


async def handle_ui_text(update,context,text):
    if text in ('📅 Сегодня','📆 Завтра','📋 Неделя','⚙️ Настройки','🔔 Вкл. оповещения','🔕 Выкл. оповещения','👥 Группа','❓ Справка'):
        clear(context)
        return False
    if text==CANCEL:
        clear(context)
        await update.message.reply_text('Главное меню',reply_markup=MAIN_KEYBOARD);return True
    if text not in ('📧 Почта','📝 Мои заметки','➕ Добавить заметку') and not context.user_data.get('ui_state'):
        return False
    if update.effective_chat.type!='private':
        await update.message.reply_text('Почта и личные заметки доступны в личном чате с ботом.');return True
    if text=='📧 Почта':
        clear(context);await email_cmd(update,SimpleNamespace(args=[]));return True
    if text=='📝 Мои заметки':
        clear(context);await notes_cmd(update,SimpleNamespace(args=[]));return True
    if text=='➕ Добавить заметку':
        await begin_note(update,context);return True
    state=context.user_data.get('ui_state')
    if state=='email_address':
        ok=await email_cmd(update,SimpleNamespace(args=[text]))
        if ok:
            context.user_data['ui_state']='email_code'
            await update.message.reply_text('Теперь пришли код из письма одним сообщением.',reply_markup=CANCEL_KEYBOARD)
    elif state=='email_code':
        ok=await email_confirm(update,SimpleNamespace(args=[text]))
        if ok:
            clear(context);await update.message.reply_text('Почта подключена.',reply_markup=MAIN_KEYBOARD)
    elif state=='note_target':
        try:parse_target(text)
        except ValueError as exc:
            await update.message.reply_text(str(exc),reply_markup=DAY_KEYBOARD);return True
        context.user_data.update(note_target=text,ui_state='note_body')
        await update.message.reply_text('Напиши текст заметки (до 200 символов). Для конкретной пары начни со времени: 10:00 Принести конспект. Без времени заметка будет на весь день.',reply_markup=CANCEL_KEYBOARD)
    elif state=='note_body':
        args=[context.user_data['note_target']]+text.split()
        ok=await note_cmd(update,SimpleNamespace(args=args))
        if ok:
            clear(context);await update.message.reply_text('Готово. Заметка появится в твоём расписании и напоминаниях.',reply_markup=MAIN_KEYBOARD)
    return True
