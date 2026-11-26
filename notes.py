"""Личные заметки. Все операции ограничены идентификатором владельца."""
from contextlib import contextmanager
from datetime import datetime,timedelta
import re
import sqlite3
import config
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from timezone_utils import now

WEEKDAYS={'пн':0,'вт':1,'ср':2,'чт':3,'пт':4,'сб':5,'вс':6,
    'понедельник':0,'вторник':1,'среда':2,'четверг':3,'пятница':4,'суббота':5,'воскресенье':6}
LABELS=('пн','вт','ср','чт','пт','сб','вс')


def parse_target(value):
    value=value.lower().strip()
    if value in WEEKDAYS:return None,WEEKDAYS[value]
    if value in ('сегодня','завтра'):
        return (now()+timedelta(days=value=='завтра')).strftime('%d.%m.%Y'),None
    try:return datetime.strptime(value,'%d.%m.%Y').strftime('%d.%m.%Y'),None
    except ValueError:raise ValueError('Укажите день: сегодня, завтра, 23.11.2026 или пн–вс.') from None


class Notes:
    def __init__(self,db_path=None):
        self.db_path=db_path if db_path is not None else config.DB_PATH
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS personal_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,
                calendar_date TEXT,weekday INTEGER,start_time TEXT,body TEXT NOT NULL,
                CHECK ((calendar_date IS NULL) != (weekday IS NULL)));
                CREATE INDEX IF NOT EXISTS idx_notes_owner ON personal_notes(user_id);''')

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.db_path,timeout=20);db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()

    def add(self,user_id,target,text,start_time=None):
        date,weekday=parse_target(target)
        text=text.strip()
        if not text or len(text)>200:raise ValueError('Текст заметки: от 1 до 200 символов.')
        if start_time:
            if not re.fullmatch(r'\d{2}:\d{2}',start_time):raise ValueError('Время пары указывается как 10:00.')
            try:datetime.strptime(start_time,'%H:%M')
            except ValueError:raise ValueError('Некорректное время пары.') from None
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT COUNT(*) FROM personal_notes WHERE user_id=?',(user_id,)).fetchone()[0]>=10:
                raise ValueError('Можно хранить до 10 заметок. Удалите ненужные через /note_del номер.')
            cur=db.execute('INSERT INTO personal_notes(user_id,calendar_date,weekday,start_time,body) VALUES(?,?,?,?,?)',
                (user_id,date,weekday,start_time,text))
            return cur.lastrowid

    def list(self,user_id,date=None,start_time=None):
        with self.connect() as db:
            rows=db.execute('SELECT * FROM personal_notes WHERE user_id=? ORDER BY id',(user_id,)).fetchall()
        result=[dict(r) for r in rows]
        if date is not None:
            weekday=datetime.strptime(date,'%d.%m.%Y').weekday()
            result=[r for r in result if r['calendar_date']==date or r['weekday']==weekday]
        if start_time is not None:
            result=[r for r in result if not r['start_time'] or r['start_time']==start_time]
        return result

    def delete(self,user_id,note_id):
        with self.connect() as db:
            return bool(db.execute('DELETE FROM personal_notes WHERE user_id=? AND id=?',(user_id,note_id)).rowcount)

    def format_day(self,user_id,date,start_time=None):
        rows=self.list(user_id,date,start_time)
        if not rows:return ''
        return '\n\nЛичные заметки:\n'+'\n'.join(
            f"• {r['start_time']+' — ' if r['start_time'] else ''}{r['body']}" for r in rows)


notes=Notes()
NOTE_HELP=('Личные заметки (до 10, текст до 200 символов):\n'
    '/note завтра Принести конспект\n/note пн Не забыть ноутбук\n'
    '/note завтра 10:00 Взять тетрадь\n/note 23.11.2026 09:00 Подготовить вопросы\n'
    '/notes — список ваших заметок\n/note_del номер — удалить заметку\n'
    'Заметка на пн–вс повторяется еженедельно. Заметка на дату действует только в этот день. '
    'Время должно совпадать с началом пары; расписание — по Москве.')


async def note_cmd(update,context):
    if update.effective_chat.type!='private':
        await update.message.reply_text('Личные заметки доступны только в личном чате с ботом.');return
    args=context.args
    if not args:
        await update.message.reply_text(NOTE_HELP);return
    target=args[0];rest=args[1:];start=None
    if rest and re.fullmatch(r'\d{1,2}:\d{2}',rest[0]):start=rest.pop(0).zfill(5)
    try:
        uid=update.effective_user.id
        note_id=notes.add(uid,target,' '.join(rest),start)
    except ValueError as exc:
        await update.message.reply_text(str(exc));return
    await update.message.reply_text(f'Заметка №{note_id} сохранена только для вас. Посмотреть: /notes. Удалить: /note_del {note_id}')
    return True


async def notes_cmd(update,context):
    if update.effective_chat.type!='private':
        await update.message.reply_text('Откройте личный чат с ботом для просмотра заметок.');return
    rows=notes.list(update.effective_user.id)
    if not rows:
        await update.message.reply_text('Заметок пока нет.\n\n'+NOTE_HELP);return
    lines=['Ваши личные заметки:']
    for row in rows:
        day=row['calendar_date'] or LABELS[row['weekday']]+' (еженедельно)'
        lines.append(f"№{row['id']} · {day}{' '+row['start_time'] if row['start_time'] else ''}\n{row['body']}")
    keyboard=InlineKeyboardMarkup([[InlineKeyboardButton(f"Удалить №{row['id']}",callback_data=f"note:del:{row['id']}")] for row in rows]+
        [[InlineKeyboardButton('Добавить заметку',callback_data='note:add')]])
    await update.message.reply_text('\n\n'.join(lines),reply_markup=keyboard)


async def note_del(update,context):
    if update.effective_chat.type!='private':
        await update.message.reply_text('Откройте личный чат с ботом для удаления заметки.');return
    try:
        if len(context.args)!=1:raise ValueError()
        ident=int(context.args[0])
    except ValueError:
        await update.message.reply_text('Укажите номер: /note_del 1. Номера видны в /notes.');return
    removed=notes.delete(update.effective_user.id,ident)
    await update.message.reply_text('Заметка удалена.' if removed else 'Заметка с таким номером не найдена у вас.')
