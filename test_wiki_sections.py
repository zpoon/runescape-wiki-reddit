import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


class WikiSectionTests(unittest.TestCase):
    def setUp(self):
        self.http = Mock()
        self.http.exceptions.RequestException = OSError
        script = Path(__file__).with_name('runescape-wiki.py')
        with patch.dict(sys.modules, praw=Mock(), requests=self.http):
            self.process = runpy.run_path(str(script))['process_comment']

    def reply(self, text, sections=None, wiki='https://runescape.wiki', description='Summary'):
        url = wiki + '/w/Chat'
        page = {'title': 'Chat', 'properties': []}
        if description:
            page['properties'].append({'name': 'description', '*': description})
        if sections is not None:
            page['tocdata'] = {'sections': sections}
        search = ['Chat', ['Chat'], [''], [url]]
        self.http.get.side_effect = [
            Mock(json=Mock(return_value=search)),
            Mock(json=Mock(return_value={'parse': page})),
        ]
        comment = Mock(body=text, subreddit='runescape')
        self.process(comment)
        comment.reply.assert_called_once()
        search_call, parse_call = self.http.get.call_args_list
        self.assertEqual(search_call.args[0], wiki + '/api.php')
        self.assertEqual(parse_call.args[0], wiki + '/api.php')
        self.assertEqual(search_call.kwargs['params']['search'], 'Chat')
        self.assertEqual(parse_call.kwargs['params']['page'], 'Chat')
        return comment.reply.call_args.args[0], parse_call.kwargs['params']['prop']

    def test_section_uses_canonical_anchor_in_both_links(self):
        result, props = self.reply('[[Chat # chat effects ]]', [{'anchor': 'Chat_effects'}])
        self.assertEqual(set(props.split('|')), {'properties', 'tocdata'})
        url = 'https://runescape.wiki/w/Chat#Chat_effects'
        self.assertIn('[Chat](' + url + ')** | ' + url, result)
        self.assertIn('> Summary', result)

    def test_modifier_and_punctuation_without_double_encoding(self):
        section = {'anchor': 'Tips:_25%_(new)', 'linkAnchor': 'Tips:_25%25_(new)'}
        result, _ = self.reply('[[os:Chat#Tips: 25% (new)]]', [section],
                               wiki='https://oldschool.runescape.wiki')
        self.assertIn('/w/Chat#Tips%3A_25%25_%28new%29)', result)

    def test_numbered_duplicate_heading(self):
        result, _ = self.reply('[[Chat#history_2]]', [{'anchor': 'History'}, {'anchor': 'History_2'}])
        self.assertIn('/w/Chat#History_2', result)

    def test_unknown_section_falls_back_to_article(self):
        result, _ = self.reply('[[Chat#Missing]]', [{'anchor': 'Overview'}])
        self.assertIn('/w/Chat)', result)
        self.assertNotIn('/w/Chat#', result)
        self.assertNotIn('Missing', result)

    def test_plain_search_keeps_existing_request(self):
        result, props = self.reply('[[Chat]]')
        self.assertEqual(props, 'properties')
        self.assertIn('/w/Chat)', result)

    def test_no_description_or_table_of_contents(self):
        result, _ = self.reply('[[Chat#History]]', description=None)
        self.assertIn('/w/Chat)', result)

    def test_empty_or_numeric_title_is_ignored(self):
        self.http.get.return_value.json.return_value = ['', [], [], []]
        comment = Mock(body='[[#History]] [[os:#Friends]] [[123#History]]', subreddit='runescape')
        self.process(comment)
        self.http.get.assert_not_called()
        comment.reply.assert_not_called()
