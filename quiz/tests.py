import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from django.test import RequestFactory, SimpleTestCase

from .views import (
    STANDARD_QUESTION_COUNTS,
    STANDARD_QUESTION_POINTS,
    STANDARD_TOTAL_SCORE,
    _accepted_question_ids,
    _get_attempt_questions,
    _is_complete_answer,
    _score_question,
    save_answers,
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

    def test_accept_requires_a_complete_valid_answer(self):
        single_choice = SimpleNamespace(
            id=1,
            question_type='SC',
            options=json.dumps(['yes', 'no']),
        )
        multiple_choice = SimpleNamespace(
            id=2,
            question_type='MC',
            options=json.dumps(['a', 'b', 'c']),
        )
        matching = SimpleNamespace(id=3, question_type='MT', options=json.dumps([]))

        self.assertTrue(_is_complete_answer(single_choice, 'yes'))
        self.assertFalse(_is_complete_answer(single_choice, ''))
        self.assertFalse(_is_complete_answer(single_choice, 'unknown'))
        self.assertTrue(_is_complete_answer(multiple_choice, ['a', 'c']))
        self.assertFalse(_is_complete_answer(multiple_choice, []))
        self.assertFalse(_is_complete_answer(multiple_choice, ['unknown']))
        self.assertTrue(_is_complete_answer(
            matching,
            {f'q_3_{index}': answer for index, answer in enumerate('ABCD', start=1)},
        ))
        self.assertFalse(_is_complete_answer(
            matching,
            {f'q_3_{index}': answer for index, answer in enumerate('ABC', start=1)},
        ))

    def test_accepted_question_ids_ignore_invalid_values(self):
        self.assertEqual(
            _accepted_question_ids({'__accepted_question_ids': [1, '2', True, 3]}),
            {1, 3},
        )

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


class SaveAnswersTests(SimpleTestCase):
    def test_accepted_answer_is_immutable(self):
        question = SimpleNamespace(
            id=11,
            test_id=1,
            question_type='SC',
            options=json.dumps(['yes', 'no']),
        )
        attempt = SimpleNamespace(
            completed=False,
            start_time=datetime.utcnow(),
            test=SimpleNamespace(time_limit=30),
            test_id=1,
            answers=json.dumps({'__question_ids': [11, 12], '11': ''}),
            save=lambda **kwargs: None,
        )
        request_factory = RequestFactory()

        with (
            patch('quiz.views.current_student', return_value=object()),
            patch('quiz.views.get_student_attempt', return_value=attempt),
            patch('quiz.views.Question.objects.filter', return_value=[question]),
        ):
            accepted_request = request_factory.post(
                '/student/save_answers/1',
                data=json.dumps({
                    'answers': {'11': 'yes', '12': ''},
                    'accepted_question_ids': [11],
                }),
                content_type='application/json',
            )
            accepted_response = save_answers(accepted_request, 1)
            self.assertEqual(accepted_response.status_code, 200)

            changed_request = request_factory.post(
                '/student/save_answers/1',
                data=json.dumps({
                    'answers': {'11': 'no', '12': ''},
                    'accepted_question_ids': [11],
                }),
                content_type='application/json',
            )
            changed_response = save_answers(changed_request, 1)

        self.assertEqual(changed_response.status_code, 200)
        saved = json.loads(attempt.answers)
        self.assertEqual(saved['11'], 'yes')
        self.assertEqual(saved['__accepted_question_ids'], [11])
