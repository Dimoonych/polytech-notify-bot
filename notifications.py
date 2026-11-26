import asyncio
import hashlib
import logging
import math
from datetime import datetime, timedelta

import schedule_service as sched
from email_service import EmailSubscriptions, send_email, smtp_ready
from formatters import format_notification
from storage import Storage
from timezone_utils import now as moscow_now
from notes import notes

logger = logging.getLogger(__name__)
storage = Storage()
subscriptions = EmailSubscriptions()


def _parse_lesson_start(date_str, time_start):
    return datetime.strptime(f'{date_str} {time_start}', '%d.%m.%Y %H:%M')


def _notify_key(date_str, time_start, title, group='', session=False):
    identity = repr((time_start, title, group, session)).encode()
    return date_str + '_' + hashlib.sha256(identity).hexdigest()


async def check_notifications(context):
    today, tomorrow = sched.today_str(), sched.tomorrow_str()
    storage.prune_notifications({today, tomorrow})
    current = moscow_now()
    for user in storage.get_subscribed_users():
        subscription = subscriptions.get(user.user_id)
        mail_enabled = bool(subscription and subscription['enabled'] and subscription['address'] and smtp_ready())
        if not user.notifications_enabled and not mail_enabled:
            continue
        for date in (today, tomorrow):
            try:
                day_data = await asyncio.to_thread(sched.get_day, user.group_name, date, user.is_session)
            except Exception:
                logger.warning('Не удалось получить расписание группы %s', user.group_name)
                continue
            for slot in day_data['day']:
                subject = slot.get('subject')
                if not subject:
                    continue
                time_range = slot['time']
                try:
                    lesson_start = _parse_lesson_start(date, time_range[0])
                except (ValueError, IndexError, TypeError):
                    continue
                if not lesson_start - timedelta(minutes=user.notify_minutes) <= current < lesson_start:
                    continue
                key = _notify_key(date, time_range[0], subject['title'], user.group_name, user.is_session)
                remaining = max(1, math.ceil((lesson_start-current).total_seconds()/60))
                text = format_notification(user.group_name, date, time_range, subject, remaining)
                text += notes.format_day(user.user_id, date, time_range[0])
                tg_key = key + ':telegram'
                legacy_key = f"{date}_{time_range[0]}_{subject['title']}"
                if user.notifications_enabled and not storage.was_notified(user.user_id, tg_key) and not storage.was_notified(user.user_id, legacy_key):
                    try:
                        await context.bot.send_message(chat_id=user.user_id, text=text)
                        storage.mark_notified(user.user_id, tg_key)
                    except Exception:
                        logger.warning('Ошибка Telegram-доставки пользователю %s', user.user_id)
                latest = subscriptions.get(user.user_id)
                if latest and latest['enabled'] and latest['address'] and smtp_ready():
                    mail_key = key + ':email:' + hashlib.sha256(latest['address'].encode()).hexdigest()
                    if storage.was_notified(user.user_id, mail_key):
                        continue
                    try:
                        await asyncio.to_thread(send_email, latest['address'],
                            f"Напоминание о паре в {time_range[0]} — {user.group_name}",
                            text + '\n\nВремя московское.\nОтключить письма: /email_off в личном чате бота.\nУдалить адрес: /email_forget.')
                        storage.mark_notified(user.user_id, mail_key)
                    except Exception:
                        logger.warning('Ошибка почтовой доставки пользователю %s', user.user_id)
