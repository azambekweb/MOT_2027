import json
from types import SimpleNamespace

from django.test import SimpleTestCase

from .views import (
    STANDARD_QUESTION_COUNTS,
    STANDARD_QUESTION_POINTS,
    STANDARD_TOTAL_SCORE,
    _get_attempt_questions,
    _score_question,
)


class StudentTestStandardTests(SimpleTestCase):
    def test_standard_questions_total_sixty_points(self):
        total = sum(
            count * STANDARD_QUESTION_POINTS[question_type]
            for question_type, count in STANDARD_QUESTION_COUNTS.items()
        )
        self.assertEqual(total, STANDARD_TOTAL_SCORE)

    def test_single_and_multiple_choice_scoring(self):
        self.assertEqual(_score_question('SC', ['yes'], ['yes', 'no'], 'yes'), 1)
        self.assertEqual(_score_question('SC', ['yes'], ['yes', 'no'], 'no'), 0)
        self.assertEqual(_score_question('MC', ['a', 'b'], ['a', 'b', 'c'], ['a', 'b']), 3)
        self.assertEqual(_score_question('MC', ['a', 'b'], ['a', 'b', 'c'], ['a', 'c']), 0)

    def test_matching_partial_credit(self):
        correct = ['A', 'B', 'C', 'D']
        options = list('ABCD')
        self.assertEqual(_score_question('MT', correct, options, list('ABCD')), 6)
        self.assertEqual(_score_question('MT', correct, options, list('ABCX')), 4)
        self.assertEqual(_score_question('MT', correct, options, list('ABXY')), 2)
        self.assertEqual(_score_question('MT', correct, options, list('AXYZ')), 0)

    def test_attempt_gets_standard_mix_and_persists_question_ids(self):
        pool = []
        question_id = 1
        for question_type, count in STANDARD_QUESTION_COUNTS.items():
            for _ in range(count + 3):
                pool.append(SimpleNamespace(id=question_id, question_type=question_type))
                question_id += 1
        attempt = SimpleNamespace(answers='{}', save=lambda **kwargs: None)

        selected, saved_state = _get_attempt_questions(attempt, pool)

        self.assertEqual(len(selected), 25)
        self.assertEqual(len({question.id for question in selected}), 25)
        self.assertEqual(
            {question_type: sum(q.question_type == question_type for q in selected)
             for question_type in STANDARD_QUESTION_COUNTS},
            STANDARD_QUESTION_COUNTS,
        )
        self.assertEqual(
            saved_state['__question_ids'],
            [question.id for question in selected],
        )
        self.assertEqual(json.loads(attempt.answers), saved_state)
        resumed, _ = _get_attempt_questions(attempt, pool)
        self.assertEqual([question.id for question in resumed], saved_state['__question_ids'])

    def test_attempt_rejects_insufficient_question_pool(self):
        pool = [
            SimpleNamespace(id=index, question_type=question_type)
            for index, question_type in enumerate(['SC'] * 15 + ['MC'] * 5)
        ]
        attempt = SimpleNamespace(answers='{}', save=lambda **kwargs: None)

        with self.assertRaises(ValueError):
            _get_attempt_questions(attempt, pool)
