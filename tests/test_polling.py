"""Кнопки должны приниматься на сетевом входе, а не только иметь обработчик."""
import unittest
from unittest.mock import MagicMock,patch
import main


class PollingTests(unittest.TestCase):
    def test_polling_accepts_inline_button_presses(self):
        app=MagicMock()
        builder=MagicMock()
        builder.token.return_value=builder
        builder.post_init.return_value=builder
        builder.build.return_value=app
        with patch.object(main.Application,'builder',return_value=builder),patch.object(main,'BOT_TOKEN','test-token'):
            main.main()
        allowed=app.run_polling.call_args.kwargs['allowed_updates']
        self.assertIn('message',allowed)
        self.assertIn('callback_query',allowed)
