"""Почтовый транспорт и подтверждаемая подписка. Сетевых вызовов при импорте нет."""
import hashlib
import hmac
import re
import secrets
import smtplib
import sqlite3
import ssl
import time
from contextlib import contextmanager
from email.message import EmailMessage

import config


def validate_address(address):
    address = address.strip()
    if len(address) > 254 or not re.fullmatch(
        r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}", address
    ):
        raise ValueError("Укажите корректный адрес: /email student@example.ru")
    local, domain = address.rsplit('@', 1)
    if len(local) > 64 or local.startswith('.') or local.endswith('.') or '..' in address:
        raise ValueError("Некорректный адрес электронной почты.")
    if any(len(label) > 63 or label.startswith('-') or label.endswith('-') for label in domain.split('.')):
        raise ValueError("Некорректный домен электронной почты.")
    return local + '@' + domain.lower()


def smtp_ready():
    return bool(config.SMTP_HOST and config.SMTP_USER and config.SMTP_PASSWORD and config.SMTP_FROM)


def send_email(address, subject, body):
    if not smtp_ready():
        raise RuntimeError("SMTP не настроен")
    message = EmailMessage()
    message['From'] = config.SMTP_FROM
    message['To'] = validate_address(address)
    message['Subject'] = subject
    message.set_content(body)
    tls = ssl.create_default_context()
    if config.SMTP_SECURITY == 'ssl':
        client = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=20, context=tls)
    elif config.SMTP_SECURITY == 'starttls':
        client = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20)
    else:
        raise ValueError("SMTP_SECURITY должен быть ssl или starttls")
    with client:
        if config.SMTP_SECURITY == 'starttls':
            client.ehlo()
            client.starttls(context=tls)
            client.ehlo()
        client.login(config.SMTP_USER, config.SMTP_PASSWORD)
        refused = client.send_message(message)
        if refused:
            raise RuntimeError("SMTP отклонил получателя")


class EmailSubscriptions:
    def __init__(self, db_path=None):
        self.db_path = db_path if db_path is not None else config.DB_PATH
        with self.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS email_subscriptions (
                user_id INTEGER PRIMARY KEY, address TEXT, enabled INTEGER NOT NULL DEFAULT 0,
                pending TEXT, digest TEXT, salt TEXT, expires REAL, attempts INTEGER DEFAULT 0,
                requested REAL NOT NULL DEFAULT 0)''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.db_path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def get(self, user_id):
        with self.connect() as db:
            row = db.execute('SELECT * FROM email_subscriptions WHERE user_id=?', (user_id,)).fetchone()
        return dict(row) if row else None

    def request(self, user_id, address, clock=None):
        address = validate_address(address)
        now = time.time() if clock is None else clock
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT requested FROM email_subscriptions WHERE user_id=?', (user_id,)).fetchone()
            if row and now - row['requested'] < 60:
                raise ValueError('Новый код можно запросить через минуту.')
            code = f'{secrets.randbelow(100000000):08d}'
            salt = secrets.token_hex(16)
            digest = hashlib.sha256((salt + code).encode()).hexdigest()
            db.execute('''INSERT INTO email_subscriptions
                (user_id,pending,digest,salt,expires,attempts,requested) VALUES(?,?,?,?,?,0,?)
                ON CONFLICT(user_id) DO UPDATE SET pending=excluded.pending,
                digest=excluded.digest,salt=excluded.salt,expires=excluded.expires,
                attempts=0,requested=excluded.requested''', (user_id,address,digest,salt,now+600,now))
        return code

    def confirm(self, user_id, code, clock=None):
        now = time.time() if clock is None else clock
        error = None
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM email_subscriptions WHERE user_id=?',(user_id,)).fetchone()
            if not row or not row['pending']:
                error = 'Сначала запросите код командой /email адрес.'
            elif row['expires'] <= now or row['attempts'] >= 5:
                error = 'Код истёк или исчерпаны попытки. Запросите новый код.'
            elif not hmac.compare_digest(row['digest'], hashlib.sha256((row['salt']+code).encode()).hexdigest()):
                db.execute('UPDATE email_subscriptions SET attempts=attempts+1 WHERE user_id=?',(user_id,))
                error = 'Неверный код. Допускается 5 попыток.'
            else:
                db.execute('''UPDATE email_subscriptions SET address=pending,enabled=1,
                    pending=NULL,digest=NULL,salt=NULL,expires=NULL,attempts=0 WHERE user_id=?''',(user_id,))
        if error:
            raise ValueError(error)

    def set_enabled(self, user_id, enabled):
        with self.connect() as db:
            row = db.execute('SELECT address FROM email_subscriptions WHERE user_id=?',(user_id,)).fetchone()
            if enabled and (not row or not row['address']):
                raise ValueError('Сначала подтвердите адрес: /email адрес.')
            db.execute('UPDATE email_subscriptions SET enabled=? WHERE user_id=?',(int(enabled),user_id))

    def forget(self, user_id):
        with self.connect() as db:
            db.execute('DELETE FROM email_subscriptions WHERE user_id=?',(user_id,))
