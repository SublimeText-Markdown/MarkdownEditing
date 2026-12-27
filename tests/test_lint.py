from unittest import TestCase
from unittest.mock import Mock, patch

from MarkdownEditing.plugins.lint import MdeMarkdownLintCommand


class TestMarkdownLintSettings(TestCase):
    def test_missing_lint_settings(self):
        view = Mock()
        view.settings.return_value = {}
        view.substr.return_value = ""
        with patch.object(MdeMarkdownLintCommand, "test", return_value=[]) as check:
            MdeMarkdownLintCommand(view).run(None)
        rules = {call[0][0].__class__.__name__: call[0][0] for call in check.call_args_list}
        self.assertNotIn("md013", rules)
        self.assertEqual(rules["md003"].settings, "any")
