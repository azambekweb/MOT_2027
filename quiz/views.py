import io
import json
import logging
import random
import secrets
from datetime import datetime, timedelta

import pytz
from django.contrib import messages
from django.db import transaction
from django.db.models import F
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from openpyxl import Workbook
from werkzeug.security import check_password_hash

from docx_import import parse_test_docx
from .admin_credentials import load_admin_credentials
from .models import Group, GroupTest, HighScore, Question, Student, StudentStats, Test, TestAttempt


TAJIKISTAN_TZ = pytz.timezone('Asia/Dushanbe')
STANDARD_QUESTION_COUNTS = {'SC': 15, 'MC': 5, 'MT': 5}
STANDARD_QUESTION_POINTS = {'SC': 1, 'MC': 3, 'MT': 6}
STANDARD_TOTAL_QUESTIONS = sum(STANDARD_QUESTION_COUNTS.values())
STANDARD_TOTAL_SCORE = 60


def get_tajikistan_time():
    return datetime.utcnow().replace(tzinfo=pytz.utc).astimezone(TAJIKISTAN_TZ)


def format_tajikistan_time(value, date_format='%d.%m.%Y %H:%M'):
    if value is None:
        return '-'
    if value.tzinfo is None:
        value = pytz.utc.localize(value)
    return value.astimezone(TAJIKISTAN_TZ).strftime(date_format)


def flash(request, message, category='info'):
    level = {
        'success': messages.SUCCESS,
        'danger': messages.ERROR,
        'warning': messages.WARNING,
        'info': messages.INFO,
    }.get(category, messages.INFO)
    messages.add_message(request, level, message)


def current_student(request):
    student_id = request.session.get('student_id')
    if not student_id:
        return None
    return Student.objects.filter(id=student_id, is_active=True).first()


def get_student_attempt(request, attempt_id):
    student = current_student(request)
    if student is None:
        return None
    return get_object_or_404(TestAttempt, id=attempt_id, student_id=student.id)


def _has_standard_distribution(questions):
    if len(questions) != STANDARD_TOTAL_QUESTIONS:
        return False
    if len({question.id for question in questions}) != STANDARD_TOTAL_QUESTIONS:
        return False
    counts = {question_type: 0 for question_type in STANDARD_QUESTION_COUNTS}
    for question in questions:
        if question.question_type not in counts:
            return False
        counts[question.question_type] += 1
    return counts == STANDARD_QUESTION_COUNTS


def _score_question(question_type, correct_answers, options, submitted):
    if question_type == 'SC':
        return STANDARD_QUESTION_POINTS['SC'] if submitted in options and submitted in correct_answers else 0
    if question_type == 'MC':
        selected = set(submitted or [])
        return (
            STANDARD_QUESTION_POINTS['MC']
            if selected and selected.issubset(set(options)) and selected == set(correct_answers)
            else 0
        )
    if question_type == 'MT':
        correct_count = sum(
            1
            for index in range(4)
            if index < len(correct_answers)
            and index < len(submitted)
            and submitted[index] == correct_answers[index]
        )
        return {
            4: STANDARD_QUESTION_POINTS['MT'],
            3: 4,
            2: 2,
        }.get(correct_count, 0)
    return 0


def _is_complete_answer(question, submitted):
    try:
        options = json.loads(question.options or '[]')
    except (TypeError, ValueError):
        options = []

    if question.question_type == 'SC':
        return isinstance(submitted, str) and submitted in options
    if question.question_type == 'MC':
        return (
            isinstance(submitted, list)
            and bool(submitted)
            and all(answer in options for answer in submitted)
        )
    if question.question_type == 'MT' and isinstance(submitted, dict):
        return all(
            submitted.get(f'q_{question.id}_{index}') in list('ABCD')
            for index in range(1, 5)
        )
    return False


def _accepted_question_ids(saved_state):
    accepted = saved_state.get('__accepted_question_ids', [])
    if not isinstance(accepted, list):
        return set()
    return {question_id for question_id in accepted if type(question_id) is int}


def _get_attempt_questions(attempt, question_pool):
    try:
        saved_state = json.loads(attempt.answers or '{}')
    except (TypeError, ValueError):
        saved_state = {}
    if not isinstance(saved_state, dict):
        saved_state = {}

    by_id = {question.id: question for question in question_pool}
    selected_ids = saved_state.get('__question_ids')
    if selected_ids is not None:
        if not isinstance(selected_ids, list):
            raise ValueError('Ин кӯшиши тест рӯйхати саволҳои дуруст надорад. Аз саҳифаи асосӣ тестро аз нав оғоз кунед.')
        if len(selected_ids) != STANDARD_TOTAL_QUESTIONS or any(type(qid) is not int for qid in selected_ids):
            raise ValueError('Рӯйхати саволҳои ин кӯшиши тест нодуруст аст. Аз саҳифаи асосӣ тестро аз нав оғоз кунед.')
        selected = [by_id[qid] for qid in selected_ids if qid in by_id]
        if _has_standard_distribution(selected):
            return selected, saved_state
        raise ValueError('Саволҳои ин кӯшиши тест ба стандарт мувофиқ нестанд. Аз саҳифаи асосӣ тестро аз нав оғоз кунед.')

    by_type = {
        question_type: [
            question for question in question_pool
            if question.question_type == question_type
        ]
        for question_type in STANDARD_QUESTION_COUNTS
    }
    if any(
        len(by_type[question_type]) < required_count
        for question_type, required_count in STANDARD_QUESTION_COUNTS.items()
    ):
        raise ValueError('Ин тест ба стандарти 25 савол (15 SC, 5 MC ва 5 MT) мувофиқ нест.')

    selected = []
    for question_type, required_count in STANDARD_QUESTION_COUNTS.items():
        selected.extend(random.sample(by_type[question_type], required_count))
    random.shuffle(selected)
    saved_state['__question_ids'] = [question.id for question in selected]
    attempt.answers = json.dumps(saved_state, ensure_ascii=False)
    attempt.save(update_fields=['answers'])
    return selected, saved_state


def index(request):
    return render(request, 'index.html')


def student_login(request):
    if request.method != 'POST':
        return redirect('index')
    submitted_code = (request.POST.get('code') or '').strip().upper()
    student = Student.objects.filter(code=submitted_code, is_active=True).first()
    if student:
        request.session.flush()
        request.session['student_id'] = student.id
        group_test = GroupTest.objects.filter(group_name=student.group_name).first()
        request.session['group_test_id'] = group_test.test_id if group_test else None
        return redirect('student_dashboard')
    flash(request, 'Коди нодуруст!', 'danger')
    return redirect('index')


def student_dashboard(request):
    if 'student_id' not in request.session:
        return redirect('index')
    student = current_student(request)
    if student is None:
        request.session.flush()
        return redirect('index')
    group_test = GroupTest.objects.filter(group_name=student.group_name).first()
    active_test = (
        Test.objects.filter(id=group_test.test_id, is_active=True).first()
        if group_test
        else Test.objects.filter(is_active=True).first()
    )
    if active_test and TestAttempt.objects.filter(
        student_id=student.id,
        test_id=active_test.id,
        completed=True,
    ).exists():
        active_test = None
    return render(request, 'student/student_dashboard.html', {
        'student': student,
        'active_test': active_test,
    })


def start_test(request, test_id):
    student = current_student(request)
    if student is None:
        return redirect('index')
    group_test = GroupTest.objects.filter(group_name=student.group_name).first()
    test = get_object_or_404(Test, id=test_id, is_active=True)
    allowed_test = (
        Test.objects.filter(id=group_test.test_id, is_active=True).first()
        if group_test
        else Test.objects.filter(is_active=True).first()
    )
    if not allowed_test or allowed_test.id != test.id:
        return redirect('student_dashboard')
    if TestAttempt.objects.filter(student_id=student.id, test_id=test_id, completed=True).exists():
        return redirect('student_results')
    with transaction.atomic():
        existing_attempt = TestAttempt.objects.select_for_update().filter(
            student_id=student.id,
            test_id=test_id,
            completed=False,
        ).first()
        if existing_attempt:
            return redirect('take_test', attempt_id=existing_attempt.id)
        attempt = TestAttempt(student_id=student.id, test_id=test_id, start_time=datetime.utcnow())
        attempt.save(force_insert=True)
        return redirect('take_test', attempt_id=attempt.id)


def take_test(request, attempt_id):
    if not current_student(request):
        return redirect('index')
    attempt = get_student_attempt(request, attempt_id)
    if attempt.completed:
        return redirect('student_results')
    deadline = attempt.start_time + timedelta(minutes=attempt.test.time_limit)
    if datetime.utcnow() > deadline + timedelta(seconds=30):
        flash(request, 'Муҳлати тест ба охир расидааст.', 'warning')
        return redirect('student_dashboard')
    all_questions = list(Question.objects.filter(test_id=attempt.test_id))
    try:
        questions, saved_state = _get_attempt_questions(attempt, all_questions)
    except ValueError as exc:
        flash(request, str(exc), 'danger')
        return redirect('student_dashboard')

    for question in questions:
        question.options_list = json.loads(question.options) if question.options else []
        question.correct_list = []
        if question.question_type == 'MT':
            question.mt_left = question.options_list[:4].copy()
            question.mt_right = question.options_list[4:].copy()
            question.correct_list = json.loads(question.correct_answers or '[]')
    time_left = max(
        0,
        int((deadline - datetime.utcnow()).total_seconds()),
    )
    return render(request, 'student/take_test.html', {
        'attempt': attempt,
        'test': attempt.test,
        'questions': questions,
        'time_left': time_left,
        'saved_answers': saved_state,
        'saved_answers_json': json.dumps(saved_state, ensure_ascii=False),
    })


def save_answers(request, attempt_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    if not current_student(request):
        return JsonResponse({'error': 'Not authorized'}, status=401)
    attempt = get_student_attempt(request, attempt_id)
    if attempt.completed:
        return JsonResponse({'error': 'Тест аллакай супорида шудааст.'}, status=409)

    deadline = attempt.start_time + timedelta(minutes=attempt.test.time_limit)
    if datetime.utcnow() > deadline + timedelta(seconds=30):
        return JsonResponse({'error': 'Муҳлати тест ба охир расидааст.'}, status=410)

    try:
        payload = json.loads(request.body or '{}')
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Маълумоти ҷавоб нодуруст аст.'}, status=400)
    answers = payload.get('answers') if isinstance(payload, dict) else None
    if not isinstance(answers, dict):
        return JsonResponse({'error': 'Маълумоти ҷавоб нодуруст аст.'}, status=400)

    try:
        current = json.loads(attempt.answers or '{}')
        if not isinstance(current, dict):
            current = {}
    except (TypeError, ValueError):
        current = {}
    question_ids = current.get('__question_ids')
    if not isinstance(question_ids, list):
        return JsonResponse({'error': 'Рӯйхати саволҳои кӯшиш нодуруст аст.'}, status=409)

    selected_ids = set(question_ids)
    accepted_ids = _accepted_question_ids(current)
    requested_accepted = payload.get('accepted_question_ids', [])
    if (
        not isinstance(requested_accepted, list)
        or any(type(question_id) is not int for question_id in requested_accepted)
    ):
        return JsonResponse({'error': 'Рӯйхати саволҳои қабулшуда нодуруст аст.'}, status=400)
    requested_accepted = set(requested_accepted)
    if not requested_accepted.issubset(selected_ids):
        return JsonResponse({'error': 'Саволи қабулшуда ба ин кӯшиш тааллуқ надорад.'}, status=400)

    question_map = {
        question.id: question
        for question in Question.objects.filter(id__in=selected_ids, test_id=attempt.test_id)
    }
    new_accepted_ids = requested_accepted - accepted_ids
    for question_id in new_accepted_ids:
        question = question_map.get(question_id)
        if question is None or not _is_complete_answer(question, answers.get(str(question_id))):
            return JsonResponse({'error': 'Барои қабул кардани савол ҷавоби пурра интихоб кунед.'}, status=400)

    for question_id in selected_ids:
        key = str(question_id)
        if key in answers and question_id not in accepted_ids:
            current[key] = answers[key]
    accepted_ids.update(requested_accepted)
    current['__accepted_question_ids'] = sorted(accepted_ids)
    if question_ids is not None:
        current['__question_ids'] = question_ids
    attempt.answers = json.dumps(current, ensure_ascii=False)
    attempt.save(update_fields=['answers'])
    return JsonResponse({'ok': True, 'saved_at': get_tajikistan_time().isoformat()})


def submit_test(request, attempt_id):
    if request.method != 'POST':
        return redirect('student_dashboard')
    if not current_student(request):
        return redirect('index')
    attempt = get_student_attempt(request, attempt_id)
    if attempt.completed:
        return redirect('student_results')
    deadline = attempt.start_time + timedelta(minutes=attempt.test.time_limit)
    all_questions = list(Question.objects.filter(test_id=attempt.test_id))
    try:
        questions, saved_state = _get_attempt_questions(attempt, all_questions)
    except ValueError as exc:
        flash(request, str(exc), 'danger')
        return redirect('student_dashboard')
    if datetime.utcnow() > deadline + timedelta(seconds=30):
        attempt.completed = True
        attempt.score = 0
        attempt.max_score = STANDARD_TOTAL_SCORE
        attempt.end_time = datetime.utcnow()
        attempt.save(update_fields=['completed', 'score', 'max_score', 'end_time'])
        flash(request, 'Муҳлати тест ба охир расид; натиҷаи холӣ сабт шуд.', 'warning')
        return redirect('student_results')

    answers = {}
    total_score = 0
    max_score = STANDARD_TOTAL_SCORE
    accepted_ids = _accepted_question_ids(saved_state)
    for question in questions:
        if question.question_type == 'SC':
            answer = (
                saved_state.get(str(question.id), '')
                if question.id in accepted_ids
                else request.POST.get(f'q_{question.id}')
            )
            if answer:
                answers[str(question.id)] = answer
            else:
                answers[str(question.id)] = ''
            total_score += _score_question(
                'SC',
                json.loads(question.correct_answers or '[]'),
                json.loads(question.options or '[]'),
                answer,
            )
        elif question.question_type == 'MC':
            selected_answers = (
                saved_state.get(str(question.id), [])
                if question.id in accepted_ids
                else request.POST.getlist(f'q_{question.id}')
            )
            if not isinstance(selected_answers, list):
                selected_answers = []
            if selected_answers:
                answers[str(question.id)] = selected_answers
            else:
                answers[str(question.id)] = []
            total_score += _score_question(
                'MC',
                json.loads(question.correct_answers or '[]'),
                json.loads(question.options or '[]'),
                selected_answers,
            )
        elif question.question_type == 'MT':
            submitted_answers = []
            saved_matching = saved_state.get(str(question.id), {})
            for index in range(1, 5):
                answer = (
                    saved_matching.get(f'q_{question.id}_{index}')
                    if question.id in accepted_ids and isinstance(saved_matching, dict)
                    else request.POST.get(f'q_{question.id}_{index}')
                )
                submitted_answers.append(answer)
                if answer:
                    answers[f'{question.id}_{index}'] = answer
            total_score += _score_question(
                'MT',
                json.loads(question.correct_answers or '[]'),
                json.loads(question.options or '[]'),
                submitted_answers,
            )

    attempt.answers = json.dumps(answers)
    attempt.score = total_score
    attempt.max_score = max_score
    attempt.end_time = datetime.utcnow()
    attempt.completed = True
    with transaction.atomic():
        attempt.save(update_fields=['answers', 'score', 'max_score', 'end_time', 'completed'])
        if max_score and total_score >= max_score * 0.95:
            if not HighScore.objects.filter(student_id=attempt.student_id, test_id=attempt.test_id).exists():
                HighScore(
                    student_id=attempt.student_id,
                    test_id=attempt.test_id,
                    score=total_score,
                    max_score=max_score,
                    achieved_at=datetime.utcnow(),
                ).save(force_insert=True)
    return redirect('student_results')


def student_results(request):
    student = current_student(request)
    if student is None:
        return redirect('index')
    attempts = TestAttempt.objects.filter(student_id=student.id, completed=True)
    return render(request, 'student/results.html', {
        'attempts': attempts,
        'format_tajikistan_time': format_tajikistan_time,
    })


def student_logout(request):
    request.session.pop('student_id', None)
    request.session.pop('group_test_id', None)
    return redirect('index')


def admin_login(request):
    if request.session.get('admin'):
        next_url = request.session.pop('admin_next', None)
        if next_url and next_url != '/admin/login':
            return redirect(next_url)
        return redirect('admin_dashboard')

    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password') or ''
        try:
            admin_name, admin_hash, admin_password, environment_configured = load_admin_credentials()
        except (OSError, ValueError, json.JSONDecodeError):
            logging.getLogger(__name__).exception('Failed to load local admin credentials')
            flash(request, 'Танзимоти маҳаллии админ хонда нашуд.', 'danger')
            return render(request, 'admin/login.html')
        try:
            valid_credentials = username == admin_name and bool(admin_hash or admin_password)
            password_matches = (
                check_password_hash(admin_hash, password)
                if admin_hash
                else bool(admin_password) and secrets.compare_digest(password, admin_password)
            )
        except (TypeError, ValueError):
            logging.getLogger(__name__).exception('Invalid admin password configuration')
            flash(request, 'Танзимоти пароли админ нодуруст аст.', 'danger')
            return render(request, 'admin/login.html')
        if valid_credentials and password_matches:
            next_url = request.session.get('admin_next')
            request.session.flush()
            request.session['admin'] = True
            request.session['app_start_time'] = format_tajikistan_time(
                get_tajikistan_time(),
                '%d.%m.%Y %H:%M:%S',
            )
            if next_url and next_url != '/admin/login':
                request.session.pop('admin_next', None)
                return redirect(next_url)
            return redirect('admin_dashboard')
        if not admin_hash and not admin_password:
            if environment_configured:
                flash(request, 'Танзимоти муҳити админ нопурра аст. ADMIN_PASSWORD ё ADMIN_PASSWORD_HASH-ро таъин кунед.', 'danger')
            else:
                flash(request, 'Пароли админ танзим нашудааст. Фармони --configure-admin-ро иҷро кунед.', 'danger')
        else:
            flash(request, 'Номи корбарӣ ё пароли нодуруст!', 'danger')
    return render(request, 'admin/login.html')


def admin_dashboard(request):
    if not request.session.get('admin'):
        return redirect('admin_login')
    current_time = get_tajikistan_time()
    active_students = Student.objects.filter(is_active=True).count()
    total_students = Student.objects.count()
    total_tests = Test.objects.count()
    active_tests = Test.objects.filter(is_active=True).count()
    inactive_tests = total_tests - active_tests
    active_attempts = TestAttempt.objects.filter(completed=False).count()
    total_attempts = TestAttempt.objects.count()
    high_scores = HighScore.objects.filter(score__gte=F('max_score') * 0.95).order_by('-score')
    high_scores_count = high_scores.count()
    today_start = datetime.now(TAJIKISTAN_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)
    today_start_utc = today_start.astimezone(pytz.utc).replace(tzinfo=None)
    today_end_utc = today_end.astimezone(pytz.utc).replace(tzinfo=None)
    completed_today = TestAttempt.objects.filter(
        completed=True,
        end_time__gte=today_start_utc,
        end_time__lt=today_end_utc,
    ).count()
    new_students_today = Student.objects.filter(
        created_at__gte=today_start_utc,
        created_at__lt=today_end_utc,
    ).count()
    student_growth = [
        Student.objects.filter(created_at__month=month).count()
        for month in range(1, 13)
    ]
    return render(request, 'admin/dashboard.html', {
        'current_time': format_tajikistan_time(current_time, '%d.%m.%Y %H:%M:%S'),
        'app_start_time': request.session.get(
            'app_start_time',
            format_tajikistan_time(current_time, '%d.%m.%Y %H:%M:%S'),
        ),
        'active_students': active_students,
        'total_students': total_students,
        'total_tests': total_tests,
        'active_tests': active_tests,
        'inactive_tests': inactive_tests,
        'active_attempts': active_attempts,
        'total_attempts': total_attempts,
        'high_scores': high_scores,
        'high_scores_count': high_scores_count,
        'completed_today': completed_today,
        'new_students_today': new_students_today,
        'student_growth': student_growth,
        'format_tajikistan_time': format_tajikistan_time,
    })


def admin_students(request):
    if not request.session.get('admin'):
        return redirect('admin_login')
    for existing_student in Student.objects.all():
        existing_student.ensure_code_format()
    if request.method == 'POST':
        group_name = request.POST.get('group_name')
        group = Group.objects.filter(name=group_name).first()
        if not group:
            flash(request, 'Гурӯҳи интихобшуда вуҷуд надорад.', 'danger')
            return redirect('admin_students')
        student = Student(
            first_name=request.POST.get('first_name'),
            last_name=request.POST.get('last_name'),
            father_name=request.POST.get('father_name'),
            group_name=group_name,
            group_ref=group,
            is_active=True,
        )
        student.generate_code()
        student.save(force_insert=True)
        StudentStats.increment_total()
        flash(request, f'Донишҷӯ бо коди {student.code} сабт шуд', 'success')
        return redirect('admin_students')

    students = list(Student.objects.filter(is_active=True))
    groups = list(Group.objects.all())
    tests = Test.objects.all()
    for student in students:
        latest_attempt = TestAttempt.objects.filter(
            student_id=student.id,
            completed=True,
        ).order_by('-end_time').first()
        if latest_attempt:
            student.last_score = latest_attempt.score
            student.start_time = latest_attempt.start_time
        else:
            student.last_score = '-'
            student.start_time = '-'
    for group in groups:
        group_test = GroupTest.objects.filter(group_name=group.name).first()
        group.selected_test_id = group_test.test_id if group_test else None
    return render(request, 'admin/students.html', {
        'students': students,
        'groups': groups,
        'tests': tests,
        'format_tajikistan_time': format_tajikistan_time,
    })


def delete_student(request, student_id):
    if not request.session.get('admin'):
        return redirect('admin_login')
    if request.method != 'POST':
        return redirect('admin_students')
    student = get_object_or_404(Student, id=student_id)
    student.soft_delete()
    flash(request, 'Донишҷӯ нест карда шуд', 'success')
    return redirect('admin_students')


def delete_group(request, group_name):
    if not request.session.get('admin'):
        return redirect('admin_login')
    if request.method != 'POST':
        return redirect('admin_students')
    for student in Student.objects.filter(group_name=group_name, is_active=True):
        student.soft_delete()
    return redirect('admin_students')


def delete_all_students(request):
    if not request.session.get('admin'):
        return redirect('admin_login')
    if request.method != 'POST':
        return redirect('admin_students')
    for student in Student.objects.filter(is_active=True):
        student.soft_delete()
    flash(request, 'Ҳамаи донишҷӯён нест карда шуданд', 'success')
    return redirect('admin_students')


def export_students(request):
    if not request.session.get('admin'):
        return redirect('admin_login')
    group_name = request.GET.get('group', 'all')
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Донишҷӯён'
    worksheet.append(['Ном', 'Насаб', 'Номи падар', 'Гурӯҳ', 'Код', 'Балл', 'Соати оғоз', 'Сана'])
    if group_name and group_name != 'all':
        students = Student.objects.filter(group_name=group_name, is_active=True)
        filename = f'students_{group_name}.xlsx'
    else:
        students = Student.objects.filter(is_active=True)
        filename = 'all_students.xlsx'
    for student in students:
        latest_attempt = TestAttempt.objects.filter(
            student_id=student.id,
            completed=True,
        ).order_by('-end_time').first()
        if latest_attempt:
            score = latest_attempt.score
            start_time = format_tajikistan_time(latest_attempt.start_time, '%H:%M')
            date = format_tajikistan_time(latest_attempt.start_time, '%Y-%m-%d')
        else:
            score = start_time = date = '-'
        worksheet.append([
            student.first_name,
            student.last_name,
            student.father_name,
            student.group_name,
            student.code,
            score,
            start_time,
            date,
        ])
    for column in worksheet.columns:
        max_length = max((len(str(cell.value or '')) for cell in column), default=0)
        worksheet.column_dimensions[column[0].column_letter].width = min(max_length + 2, 30)
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return FileResponse(
        output,
        as_attachment=True,
        filename=filename,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def create_group(request):
    if not request.session.get('admin'):
        return redirect('admin_login')
    if request.method != 'POST':
        return redirect('admin_students')
    group_name = request.POST.get('group_name')
    if not group_name:
        flash(request, 'Лутфан номи гурӯҳро ворид кунед!', 'danger')
        return redirect('admin_students')
    if Group.objects.filter(name=group_name).exists():
        flash(request, f'Гурӯҳи "{group_name}" аллакай вуҷуд дорад!', 'warning')
    else:
        Group(name=group_name).save(force_insert=True)
        flash(request, f'Гурӯҳи "{group_name}" бомуваффақият эҷод шуд!', 'success')
    return redirect('admin_students')


def create_test(request):
    if not request.session.get('admin'):
        return redirect('admin_login')
    if request.method != 'POST':
        return render(request, 'admin/create_test.html')
    title = (request.POST.get('title') or '').strip()
    description = (request.POST.get('description') or '').strip()
    try:
        time_limit = int(request.POST.get('time_limit') or 50)
    except (TypeError, ValueError):
        time_limit = 50
    time_limit = max(1, min(time_limit, 300))
    upload = request.FILES.get('test_file')
    if not title or not upload or not upload.name:
        flash(request, 'Номи тест ва файли .docx лозим аст.', 'danger')
        return redirect('create_test')
    if not upload.name.lower().endswith('.docx'):
        flash(request, 'Танҳо файли .docx қабул мешавад.', 'danger')
        return redirect('create_test')
    try:
        parsed_questions = parse_test_docx(upload)
        sc_count = sum(1 for item in parsed_questions if item['type'] == 'SC')
        mc_count = sum(1 for item in parsed_questions if item['type'] == 'MC')
        mt_count = sum(1 for item in parsed_questions if item['type'] == 'MT')
        if (
            sc_count < STANDARD_QUESTION_COUNTS['SC']
            or mc_count < STANDARD_QUESTION_COUNTS['MC']
            or mt_count < STANDARD_QUESTION_COUNTS['MT']
        ):
            raise ValueError(
                f'Тақсимоти стандартӣ лозим аст: 15 SC / 5 MC / 5 MT. '
                f'Ёфт шуд: {sc_count} SC / {mc_count} MC / {mt_count} MT.'
            )
        with transaction.atomic():
            test = Test(title=title, description=description, time_limit=time_limit)
            test.save(force_insert=True)
            for item in parsed_questions:
                Question(
                    test_id=test.id,
                    question_type=item['type'],
                    question_text=item['text'],
                    options=json.dumps(item['options'], ensure_ascii=False),
                    correct_answers=json.dumps(item['correct'], ensure_ascii=False),
                    points=STANDARD_QUESTION_POINTS[item['type']],
                ).save(force_insert=True)
    except Exception as exc:
        logging.getLogger(__name__).exception('DOCX test import failed')
        flash(request, f'Файли DOCX хонда нашуд: {exc}', 'danger')
        return redirect('create_test')
    flash(
        request,
        f'Бонки тестии «{title}» бо {len(parsed_questions)} савол омода шуд. '
        'Ба ҳар донишҷӯ 25 савол бо ҷамъбасти 60 хол пешниҳод мешавад.',
        'success',
    )
    return redirect('test_list')


def test_list(request):
    if not request.session.get('admin'):
        return redirect('admin_login')
    tests = list(Test.objects.all())
    for test in tests:
        test.sc_count = Question.objects.filter(test_id=test.id, question_type='SC').count()
        test.mc_count = Question.objects.filter(test_id=test.id, question_type='MC').count()
        test.mt_count = Question.objects.filter(test_id=test.id, question_type='MT').count()
    return render(request, 'admin/test_list.html', {'tests': tests})


def view_test(request, test_id):
    if not request.session.get('admin'):
        return redirect('admin_login')
    test = get_object_or_404(Test, id=test_id)
    questions = list(Question.objects.filter(test_id=test_id))
    for question in questions:
        question.options_list = json.loads(question.options) if question.options else []
        question.correct_list = json.loads(question.correct_answers) if question.correct_answers else []
    return render(request, 'admin/view_test.html', {'test': test, 'questions': questions})


def toggle_test(request, test_id):
    if not request.session.get('admin'):
        return redirect('admin_login')
    if request.method != 'POST':
        return redirect('test_list')
    test = get_object_or_404(Test, id=test_id)
    test.is_active = not test.is_active
    test.save(update_fields=['is_active'])
    return redirect('test_list')


def delete_test(request, test_id):
    if not request.session.get('admin'):
        return redirect('admin_login')
    if request.method != 'POST':
        return redirect('test_list')
    test = get_object_or_404(Test, id=test_id)
    with transaction.atomic():
        TestAttempt.objects.filter(test_id=test_id).delete()
        Question.objects.filter(test_id=test_id).delete()
        HighScore.objects.filter(test_id=test_id).delete()
        GroupTest.objects.filter(test_id=test_id).delete()
        test.delete()
    flash(request, 'Тест нест карда шуд!', 'success')
    return redirect('test_list')


def set_group_test(request):
    if not request.session.get('admin'):
        return JsonResponse({'error': 'Not authorized'}, status=401)
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    try:
        data = json.loads(request.body or b'{}')
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Дархост нодуруст аст'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'error': 'Дархост нодуруст аст'}, status=400)
    group_name = data.get('group_name')
    test_id = data.get('test_id')
    if not group_name:
        return JsonResponse({'error': 'Номи гурӯҳ лозим аст'}, status=400)
    try:
        if not Group.objects.filter(name=group_name).exists():
            return JsonResponse({'error': 'Гурӯҳ вуҷуд надорад'}, status=404)
        if test_id:
            try:
                test_id = int(test_id)
            except (TypeError, ValueError):
                return JsonResponse({'error': 'Рақами тест нодуруст аст'}, status=400)
            if not Test.objects.filter(id=test_id, is_active=True).exists():
                return JsonResponse({'error': 'Тести фаъол вуҷуд надорад'}, status=404)
            assignment = GroupTest.objects.filter(group_name=group_name).first()
            if assignment:
                assignment.test_id = test_id
                assignment.assigned_at = datetime.utcnow()
                assignment.save(update_fields=['test_id', 'assigned_at'])
            else:
                GroupTest(
                    group_name=group_name,
                    test_id=test_id,
                    assigned_at=datetime.utcnow(),
                ).save(force_insert=True)
        else:
            GroupTest.objects.filter(group_name=group_name).delete()
        return JsonResponse({
            'success': True,
            'message': f'Тест барои гурӯҳи "{group_name}" интихоб шуд',
        })
    except Exception as exc:
        logging.getLogger(__name__).exception('Failed to update group test assignment')
        return JsonResponse({'error': str(exc)}, status=500)


def get_group_test(request, group_name):
    if not request.session.get('admin'):
        return JsonResponse({'error': 'Not authorized'}, status=401)
    assignment = GroupTest.objects.filter(group_name=group_name).select_related('test').first()
    if assignment:
        return JsonResponse({
            'test_id': assignment.test_id,
            'test_title': assignment.test.title if assignment.test else '',
        })
    return JsonResponse({'test_id': None})


def delete_student_ajax(request, student_id):
    if not request.session.get('admin'):
        return JsonResponse({'error': 'Not authorized'}, status=401)
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    student = get_object_or_404(Student, id=student_id)
    student_name = f'{student.first_name} {student.last_name}'
    student.soft_delete()
    return JsonResponse({
        'success': True,
        'message': f'Донишҷӯ "{student_name}" нест карда шуд',
    })


def delete_group_ajax(request):
    if not request.session.get('admin'):
        return JsonResponse({'error': 'Not authorized'}, status=401)
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    try:
        data = json.loads(request.body or b'{}')
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Дархост нодуруст аст'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'error': 'Дархост нодуруст аст'}, status=400)
    group_name = data.get('group_name')
    if not group_name:
        return JsonResponse({'error': 'Номи гурӯҳ лозим аст'}, status=400)
    try:
        with transaction.atomic():
            students = list(Student.objects.filter(group_name=group_name, is_active=True))
            for student in students:
                student.soft_delete()
            GroupTest.objects.filter(group_name=group_name).delete()
            group = Group.objects.filter(name=group_name).first()
            if group:
                group.delete()
        return JsonResponse({
            'success': True,
            'message': f'Гурӯҳи "{group_name}" ва {len(students)} донишҷӯ бомуваффақият нест карда шуд',
        })
    except Exception as exc:
        logging.getLogger(__name__).exception('Failed to delete group')
        return JsonResponse({'error': str(exc)}, status=500)


def admin_logout(request):
    request.session.pop('admin', None)
    return redirect('admin_login')
