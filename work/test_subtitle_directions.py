import unittest
from subtitle_directions import strip_language_directions
from subtitle_voice import SubtitleGate
from openai_speech import clean_spoken_text


class LanguageDirectionTests(unittest.TestCase):
    def test_observed_ocr_and_bracketed_directions(self):
        for prefix in ('По-испански ', '(по-русски) ', '[говорит на английском языке] ',
                       'Говорит по-французски: ', 'По испански ', '{на японском} '):
            with self.subTest(prefix=prefix):
                self.assertEqual(strip_language_directions(prefix+'Вам тут делать нечего.'),
                                 'Вам тут делать нечего.')
        self.assertEqual(strip_language_directions('Привет! [по-испански] Уходите.'),
                         'Привет! Уходите.')

    def test_marker_only_silent_in_gate_and_synthesis(self):
        for text in ('[по-испански]', '(говорит по-русски)', 'По-испански', 'На китайском языке'):
            gate=SubtitleGate()
            for stamp in (0,.2,.4):
                self.assertIsNone(gate.update_dialogue(text,'Джейсон',stamp))
            self.assertEqual(clean_spoken_text(text),'')

    def test_dialogue_about_languages_and_other_directions_remains(self):
        for text in ('Я говорю по-испански.', 'По-русски это называется иначе.',
                     'Скажи это на русском языке!', 'По-человечески попросить нельзя?',
                     '[смеётся] Привет!', '«По-испански» — название фильма.'):
            self.assertEqual(strip_language_directions(text),text)

    def test_direction_changes_do_not_repeat_or_corrupt_extension(self):
        gate=SubtitleGate()
        gate.update_dialogue('[по-испански] Уходите немедленно.','Работница',0)
        cue=gate.update_dialogue('[по-испански] Уходите немедленно.','Работница',.2)
        self.assertEqual(cue.text,'Уходите немедленно.')
        for stamp in (.4,.6):
            self.assertIsNone(gate.update_dialogue('Уходите немедленно.','Работница',stamp))
        extended='По-испански Уходите немедленно. Я вызову охрану!'
        gate.update_dialogue(extended,'Работница',.8)
        self.assertEqual(gate.update_dialogue(extended,'Работница',1).text,'Я вызову охрану!')


if __name__=='__main__':
    unittest.main()
