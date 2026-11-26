from pathlib import Path
from datetime import datetime
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch,AsyncMock
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import notes as module
from notes import Notes


class NotesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'notes.db'
        self.n=Notes(self.path)
    def tearDown(self):self.temp.cleanup()

    def test_dated_note_persistence(self):
        self.n.add(1,'23.11.2026','Конспект')
        self.assertEqual(Notes(self.path).list(1,'23.11.2026')[0]['body'],'Конспект')

    def test_weekday_repeats(self):
        self.n.add(1,'пн','Ноутбук')
        self.assertEqual(len(self.n.list(1,'23.11.2026')),1)
        self.assertEqual(len(self.n.list(1,'30.11.2026')),1)
        self.assertFalse(self.n.list(1,'24.11.2026'))

    def test_lesson_filter(self):
        self.n.add(1,'23.11.2026','На день')
        self.n.add(1,'23.11.2026','На пару','10:00')
        self.assertEqual(len(self.n.list(1,'23.11.2026','10:00')),2)
        self.assertEqual(len(self.n.list(1,'23.11.2026','12:00')),1)

    def test_owner_isolation(self):
        self.n.add(1,'пн','Секрет первого')
        self.n.add(2,'пн','Секрет второго')
        text=self.n.format_day(1,'23.11.2026','10:00')
        self.assertIn('Секрет первого',text)
        self.assertNotIn('Секрет второго',text)

    def test_delete_requires_owner(self):
        ident=self.n.add(1,'пн','Тетрадь')
        self.assertFalse(self.n.delete(2,ident))
        self.assertEqual(len(self.n.list(1)),1)
        self.assertTrue(self.n.delete(1,ident))
        self.assertFalse(self.n.list(1))

    def test_invalid_target(self):
        for day in ['35.11.2026','иногда','31.02.2026']:
            with self.assertRaises(ValueError):self.n.add(1,day,'Текст')

    def test_invalid_time(self):
        for time in ['25:00','10:70','9:00','abc']:
            with self.assertRaises(ValueError):self.n.add(1,'пн','Текст',time)

    def test_limits(self):
        for text in ['', 'x'*201]:
            with self.assertRaises(ValueError):self.n.add(1,'пн',text)
        for _ in range(10):self.n.add(1,'пн','Текст')
        with self.assertRaises(ValueError):self.n.add(1,'пн','Ещё')
        self.n.add(2,'пн','Лимит индивидуальный')

    def test_relative_dates(self):
        with patch.object(module,'now',return_value=datetime(2026,11,21,23,55)):
            self.n.add(1,'завтра','Текст')
            self.n.add(1,'сегодня','Сегодня')
        self.assertEqual(self.n.list(1)[0]['calendar_date'],'22.11.2026')
        self.assertEqual(self.n.list(1)[1]['calendar_date'],'21.11.2026')

    def test_other_date_not_included(self):
        self.n.add(1,'23.11.2026','Только на дату')
        self.assertEqual(self.n.format_day(1,'24.11.2026'),'')

    def test_weekday_lesson_combined(self):
        self.n.add(1,'понедельник','Каждый понедельник на пару','10:00')
        self.assertEqual(len(self.n.list(1,'30.11.2026','10:00')),1)
        self.assertFalse(self.n.list(1,'30.11.2026','11:00'))
        self.assertFalse(self.n.list(1,'01.12.2026','10:00'))


class PrivacyTests(unittest.IsolatedAsyncioTestCase):
    async def test_group_commands_do_not_expose_or_modify_notes(self):
        update=SimpleNamespace(effective_chat=SimpleNamespace(type='group'),effective_user=SimpleNamespace(id=1),
            message=SimpleNamespace(reply_text=AsyncMock()))
        ctx=SimpleNamespace(args=['пн','Текст'])
        with patch.object(module,'notes') as store:
            for handler in [module.note_cmd,module.notes_cmd,module.note_del]:await handler(update,ctx)
            store.add.assert_not_called();store.list.assert_not_called();store.delete.assert_not_called()
        self.assertEqual(update.message.reply_text.await_count,3)

    async def test_group_schedule_does_not_expose_notes(self):
        import handlers
        update=SimpleNamespace(effective_chat=SimpleNamespace(type='group'),effective_user=SimpleNamespace(id=1),
            message=SimpleNamespace(reply_text=AsyncMock()))
        settings=SimpleNamespace(group_name='253-331',is_session=False)
        day=dict(group='253-331',date='23.11.2026',day=[])
        with patch.object(handlers,'_get_settings',return_value=settings),patch.object(handlers.sched,'get_day',return_value=day),patch.object(handlers,'notes') as store:
            await handlers._send_day(update,'23.11.2026','Расписание')
            store.format_day.assert_not_called()


if __name__=='__main__':unittest.main()
