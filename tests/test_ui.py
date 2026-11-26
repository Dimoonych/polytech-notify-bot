import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
import ui_flows as ui


class ButtonTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.update=SimpleNamespace(effective_user=SimpleNamespace(id=1),effective_chat=SimpleNamespace(type='private'),
            message=SimpleNamespace(reply_text=AsyncMock()))
        self.context=SimpleNamespace(user_data={})

    async def test_note_wizard(self):
        await ui.handle_ui_text(self.update,self.context,'➕ Добавить заметку')
        self.assertEqual(self.context.user_data['ui_state'],'note_target')
        await ui.handle_ui_text(self.update,self.context,'Пн')
        self.assertEqual(self.context.user_data['ui_state'],'note_body')
        with patch.object(ui,'note_cmd',new=AsyncMock(return_value=True)) as create:
            await ui.handle_ui_text(self.update,self.context,'10:00 Взять тетрадь')
            self.assertEqual(create.call_args.args[1].args,['Пн','10:00','Взять','тетрадь'])
        self.assertFalse(self.context.user_data)

    async def test_email_wizard(self):
        self.context.user_data['ui_state']='email_address'
        with patch.object(ui,'email_cmd',new=AsyncMock(return_value=True)) as request:
            await ui.handle_ui_text(self.update,self.context,'student@example.ru')
            self.assertEqual(request.call_args.args[1].args,['student@example.ru'])
        self.assertEqual(self.context.user_data['ui_state'],'email_code')
        with patch.object(ui,'email_confirm',new=AsyncMock(return_value=True)):
            await ui.handle_ui_text(self.update,self.context,'12345678')
        self.assertFalse(self.context.user_data)

    async def test_callback_uses_human_owner(self):
        query=SimpleNamespace(answer=AsyncMock(),data='note:del:5',from_user=SimpleNamespace(id=1),
            message=SimpleNamespace(chat=SimpleNamespace(type='private'),from_user=SimpleNamespace(id=999),reply_text=AsyncMock()))
        with patch.object(ui,'notes') as store,patch.object(ui,'notes_cmd',new=AsyncMock()):
            await ui.callback(SimpleNamespace(callback_query=query),self.context)
            store.delete.assert_called_once_with(1,5)

    async def test_navigation_cancels_input(self):
        self.context.user_data.update(ui_state='note_body',note_target='пн')
        handled=await ui.handle_ui_text(self.update,self.context,'📅 Сегодня')
        self.assertFalse(handled)
        self.assertFalse(self.context.user_data)
