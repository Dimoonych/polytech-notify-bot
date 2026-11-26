import asyncio
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from email_service import EmailSubscriptions, validate_address, send_email
from storage import Storage, UserSettings
import notifications as n
from notes import Notes


class SubscriptionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'db.sqlite'
        self.s = EmailSubscriptions(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_address_validation(self):
        self.assertEqual(validate_address(' Student@EXAMPLE.ru '), 'Student@example.ru')
        for bad in ['x', 'x@y', 'x@-a.ru', '.x@b.ru', 'x..y@b.ru', 'x@b.ru\nBcc: z@b.ru']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_address(bad)

    def test_unconfirmed_address_disabled(self):
        code = self.s.request(1,'a@example.ru',1000)
        row = self.s.get(1)
        self.assertFalse(row['enabled'])
        self.assertIsNone(row['address'])
        self.assertNotEqual(row['digest'],code)

    def test_confirm_and_reopen_database(self):
        code=self.s.request(1,'a@example.ru',1000)
        self.s.confirm(1,code,1001)
        row=EmailSubscriptions(self.path).get(1)
        self.assertTrue(row['enabled'])
        self.assertEqual(row['address'],'a@example.ru')
        self.assertIsNone(row['digest'])

    def test_expired_code(self):
        code=self.s.request(1,'a@example.ru',1000)
        with self.assertRaises(ValueError): self.s.confirm(1,code,1600)

    def test_wrong_attempts_persist(self):
        code=self.s.request(1,'a@example.ru',1000)
        for _ in range(5):
            with self.assertRaises(ValueError): self.s.confirm(1,'wrong',1001)
        self.assertEqual(self.s.get(1)['attempts'],5)
        with self.assertRaises(ValueError): self.s.confirm(1,code,1002)

    def test_request_rate_limit(self):
        self.s.request(1,'a@example.ru',1000)
        with self.assertRaises(ValueError): self.s.request(1,'a@example.ru',1059)
        self.s.request(1,'a@example.ru',1060)

    def test_replaced_code_and_ownership(self):
        first=self.s.request(1,'a@example.ru',1000)
        second=self.s.request(1,'b@example.ru',1060)
        with self.assertRaises(ValueError): self.s.confirm(1,first,1061)
        with self.assertRaises(ValueError): self.s.confirm(2,second,1061)
        self.s.confirm(1,second,1061)
        self.assertEqual(self.s.get(1)['address'],'b@example.ru')

    def test_off_on_forget(self):
        with self.assertRaises(ValueError): self.s.set_enabled(1,True)
        code=self.s.request(1,'a@example.ru',1000)
        self.s.confirm(1,code,1001)
        self.s.set_enabled(1,False)
        self.assertFalse(self.s.get(1)['enabled'])
        self.s.set_enabled(1,True)
        self.assertTrue(self.s.get(1)['enabled'])
        self.s.forget(1)
        self.assertIsNone(self.s.get(1))


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=Path(self.temp.name)/'db.sqlite'
        self.storage=Storage(self.db)
        self.sub=EmailSubscriptions(self.db)
        self.storage.save_user(UserSettings(1,'253-331',15,True,False))
        code=self.sub.request(1,'a@example.ru')
        self.sub.confirm(1,code)
        self.ctx=SimpleNamespace(bot=SimpleNamespace(send_message=AsyncMock()))
        subject=dict(title='Математика',type='Лекция',teachers=['Преподаватель'],rooms=['101'])
        self.day=dict(day=[dict(time=['10:00','11:30'],subject=subject)])
        self.patches=[patch.object(n,'storage',self.storage),patch.object(n,'subscriptions',self.sub),
            patch.object(n,'notes',Notes(self.db)),
            patch.object(n,'moscow_now',return_value=datetime(2026,11,21,9,45)),
            patch.object(n.sched,'today_str',return_value='21.11.2026'),
            patch.object(n.sched,'tomorrow_str',return_value='22.11.2026'),
            patch.object(n.sched,'get_day',return_value=self.day),patch.object(n,'smtp_ready',return_value=True),
            patch.object(n,'send_email')]
        self.mocks=[p.start() for p in self.patches]
        self.mail=self.mocks[-1]

    async def asyncTearDown(self):
        for p in reversed(self.patches): p.stop()
        self.temp.cleanup()

    async def test_channels_delivered_once(self):
        await n.check_notifications(self.ctx)
        await n.check_notifications(self.ctx)
        self.assertEqual(self.ctx.bot.send_message.await_count,1)
        self.assertEqual(self.mail.call_count,1)

    async def test_mail_failure_retries_without_duplicate_telegram(self):
        self.mail.side_effect=RuntimeError('SMTP unavailable')
        await n.check_notifications(self.ctx)
        self.mail.side_effect=None
        await n.check_notifications(self.ctx)
        await n.check_notifications(self.ctx)
        self.assertEqual(self.ctx.bot.send_message.await_count,1)
        self.assertEqual(self.mail.call_count,2)

    async def test_telegram_failure_does_not_block_email(self):
        self.ctx.bot.send_message.side_effect=RuntimeError('blocked')
        await n.check_notifications(self.ctx)
        self.mail.assert_called_once()

    async def test_email_without_telegram(self):
        user=self.storage.get_user(1)
        user.notifications_enabled=False
        self.storage.save_user(user)
        await n.check_notifications(self.ctx)
        self.ctx.bot.send_message.assert_not_awaited()
        self.mail.assert_called_once()

    async def test_disabled_email(self):
        self.sub.set_enabled(1,False)
        await n.check_notifications(self.ctx)
        self.mail.assert_not_called()
        self.ctx.bot.send_message.assert_awaited_once()

    async def test_after_start_no_delivery(self):
        with patch.object(n,'moscow_now',return_value=datetime(2026,11,21,10,0)):
            await n.check_notifications(self.ctx)
        self.mail.assert_not_called()
        self.ctx.bot.send_message.assert_not_awaited()

    async def test_outside_notification_window(self):
        with patch.object(n,'moscow_now',return_value=datetime(2026,11,21,9,44)):
            await n.check_notifications(self.ctx)
        self.mail.assert_not_called()

    async def test_schedule_failure_isolated(self):
        with patch.object(n.sched,'get_day',side_effect=ValueError('no data')):
            await n.check_notifications(self.ctx)
        self.mail.assert_not_called()

    async def test_key_includes_group(self):
        self.assertNotEqual(n._notify_key('21.11.2026','10:00','Математика','A'),n._notify_key('21.11.2026','10:00','Математика','B'))

    async def test_personal_notes_in_both_channels(self):
        n.notes.add(1,'21.11.2026','Мой конспект','10:00')
        n.notes.add(2,'21.11.2026','Чужая заметка','10:00')
        await n.check_notifications(self.ctx)
        tg_text=self.ctx.bot.send_message.call_args.kwargs['text']
        mail_text=self.mail.call_args.args[2]
        for text in (tg_text,mail_text):
            self.assertIn('Мой конспект',text)
            self.assertNotIn('Чужая заметка',text)


if __name__=='__main__':
    unittest.main()
