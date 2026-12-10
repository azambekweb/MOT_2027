import random
import string
import re
from datetime import datetime

from django.db import models


class Group(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=50, unique=True)
    created_at = models.DateTimeField(default=datetime.utcnow, null=True)

    class Meta:
        managed = False
        db_table = 'group'


class Student(models.Model):
    id = models.AutoField(primary_key=True)
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    father_name = models.CharField(max_length=50)
    group_name = models.CharField(max_length=50)
    group_ref = models.ForeignKey(
        Group,
        on_delete=models.SET_NULL,
        null=True,
        db_column='group_id',
        related_name='students',
    )
    code = models.CharField(max_length=20, unique=True)
    created_at = models.DateTimeField(default=datetime.utcnow, null=True)
    deleted_at = models.DateTimeField(null=True)
    is_active = models.BooleanField(default=True, null=True)

    class Meta:
        managed = False
        db_table = 'student'

    def generate_code(self):
        alphabet = string.ascii_uppercase + string.digits
        for _ in range(1000):
            code = ''.join(random.SystemRandom().choice(alphabet) for _ in range(8))
            if not Student.objects.filter(code=code).exists():
                self.code = code
                return code
        raise RuntimeError('Коди холии донишҷӯ ёфт нашуд; рақамҳои кодро зиёд кунед.')

    def ensure_code_format(self):
        if re.fullmatch(r'[A-Z0-9]{8}', self.code or ''):
            return False
        self.generate_code()
        self.save(update_fields=['code'])
        return True

    def soft_delete(self):
        self.is_active = False
        self.deleted_at = datetime.utcnow()
        self.save(update_fields=['is_active', 'deleted_at'])


class StudentStats(models.Model):
    id = models.AutoField(primary_key=True)
    total_students_ever = models.IntegerField(default=0, null=True)
    last_updated = models.DateTimeField(default=datetime.utcnow, null=True)

    class Meta:
        managed = False
        db_table = 'student_stats'

    @classmethod
    def increment_total(cls):
        stats = cls.objects.first()
        if stats is None:
            stats = cls(total_students_ever=1)
            stats.save(force_insert=True)
        else:
            stats.total_students_ever += 1
            stats.last_updated = datetime.utcnow()
            stats.save(update_fields=['total_students_ever', 'last_updated'])
        return stats.total_students_ever


class Test(models.Model):
    id = models.AutoField(primary_key=True)
    title = models.CharField(max_length=100)
    description = models.TextField(null=True)
    time_limit = models.IntegerField(default=50, null=True)
    is_active = models.BooleanField(default=True, null=True)
    created_at = models.DateTimeField(default=datetime.utcnow, null=True)

    class Meta:
        managed = False
        db_table = 'test'


class Question(models.Model):
    id = models.AutoField(primary_key=True)
    test = models.ForeignKey(Test, on_delete=models.CASCADE, db_column='test_id', related_name='questions')
    question_type = models.CharField(max_length=10, null=True)
    question_text = models.TextField()
    options = models.TextField(null=True)
    correct_answers = models.TextField(null=True)
    points = models.IntegerField(default=0, null=True)

    class Meta:
        managed = False
        db_table = 'question'


class TestAttempt(models.Model):
    id = models.AutoField(primary_key=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        null=True,
        db_column='student_id',
        related_name='attempts',
    )
    test = models.ForeignKey(Test, on_delete=models.CASCADE, db_column='test_id', related_name='attempts')
    start_time = models.DateTimeField(default=datetime.utcnow, null=True)
    end_time = models.DateTimeField(null=True)
    score = models.FloatField(default=0, null=True)
    max_score = models.FloatField(default=100, null=True)
    answers = models.TextField(null=True)
    completed = models.BooleanField(default=False, null=True)

    class Meta:
        managed = False
        db_table = 'test_attempt'


class HighScore(models.Model):
    id = models.AutoField(primary_key=True)
    student = models.ForeignKey(
        Student,
        on_delete=models.SET_NULL,
        null=True,
        db_column='student_id',
        related_name='high_scores',
    )
    test = models.ForeignKey(Test, on_delete=models.CASCADE, db_column='test_id', related_name='high_scores')
    score = models.FloatField()
    max_score = models.FloatField(default=100, null=True)
    achieved_at = models.DateTimeField(default=datetime.utcnow, null=True)

    class Meta:
        managed = False
        db_table = 'high_score'


class GroupTest(models.Model):
    id = models.AutoField(primary_key=True)
    group_name = models.CharField(max_length=50)
    test = models.ForeignKey(Test, on_delete=models.CASCADE, db_column='test_id', related_name='group_test_assignments')
    assigned_at = models.DateTimeField(default=datetime.utcnow, null=True)

    class Meta:
        managed = False
        db_table = 'group_test'

    def __str__(self):
        return f'<GroupTest {self.group_name} -> Test {self.test_id}>'
