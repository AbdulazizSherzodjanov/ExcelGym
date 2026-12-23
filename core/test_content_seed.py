from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from .models import (
    CareerPath, DailyChallenge, Exercise, ExerciseDataset, ExerciseProgress,
    Lesson, LessonProgress, Simulation, Submission,
)


class LaunchContentSeedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_curriculum', verbosity=0)
        call_command('seed_exercises', verbosity=0)
        call_command('seed_simulations', verbosity=0)
        cls.user = User.objects.create_user(username='content-preservation', password='StrongPass!2026')
        cls.lesson = Lesson.objects.get(course__slug='excel-foundations', slug='sum')
        cls.exercise = Exercise.objects.get(slug='add-the-weekly-sales')
        cls.lesson_progress = LessonProgress.objects.create(
            user=cls.user, lesson=cls.lesson, completed_at=timezone.now(),
        )
        cls.exercise_progress = ExerciseProgress.objects.create(
            user=cls.user, exercise=cls.exercise, attempts_count=2, best_score=100,
            points_earned=cls.exercise.points, completed_at=timezone.now(),
        )
        cls.original_submission = Submission.objects.create(
            user=cls.user, exercise=cls.exercise, submitted_answer={'Sales': {'B7': '=SUM(B2:B6)'}},
            score=100, is_correct=True, attempt_number=1, points_awarded=cls.exercise.points,
        )
        cls.lesson_completed_at = cls.lesson_progress.completed_at
        cls.exercise_completed_at = cls.exercise_progress.completed_at

    def test_seed_is_idempotent_and_preserves_existing_learning_records(self):
        first_output = StringIO()
        second_output = StringIO()
        call_command('seed_content', stdout=first_output, verbosity=0)
        call_command('seed_content', stdout=second_output, verbosity=0)

        self.assertIn('180 core lessons', first_output.getvalue())
        self.assertIn('100 career lessons', first_output.getvalue())
        self.assertIn('200 published exercises', first_output.getvalue())
        self.assertIn('50 challenges', first_output.getvalue())
        self.assertIn('0 created', second_output.getvalue())
        self.assertEqual(Lesson.objects.filter(career_path__isnull=True, course__slug__in=[
            'excel-foundations', 'formulas-functions', 'data-analysis', 'business-workflows',
        ]).count(), 180)
        self.assertEqual(Lesson.objects.filter(career_path__isnull=False).count(), 100)
        self.assertEqual(Lesson.objects.filter(access_level='free').count(), 280)
        self.assertEqual(Lesson.objects.filter(access_level='pro').count(), 0)
        for path_slug in ('data-analyst', 'financial-analyst', 'accountant', 'operations-specialist'):
            self.assertEqual(CareerPath.objects.get(slug=path_slug).lessons.count(), 25)
        self.assertEqual(Exercise.objects.filter(is_published=True).exclude(slug__startswith='engine-').count(), 200)
        self.assertEqual(ExerciseDataset.objects.filter(exercise__slug__startswith='launch-').count(), 190)
        self.assertEqual(DailyChallenge.objects.count(), 50)
        self.assertEqual(Simulation.objects.count(), 4)
        self.assertEqual(LessonProgress.objects.get(pk=self.lesson_progress.pk).completed_at, self.lesson_completed_at)
        self.assertEqual(ExerciseProgress.objects.get(pk=self.exercise_progress.pk).completed_at, self.exercise_completed_at)
        self.assertEqual(Submission.objects.filter(pk=self.original_submission.pk).count(), 1)
        iferror = Lesson.objects.get(course__slug='excel-foundations', slug='iferror-for-missing-results')
        self.assertIn('returns the original result', iferror.content)
        self.assertEqual(iferror.formula_examples[0]['formula'], '=IFERROR(B2/C2,"Review")')

    def test_career_path_page_shows_its_linked_learning_sequence(self):
        call_command('seed_content', verbosity=0)
        response = self.client.get('/careers/data-analyst/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CAREER LEARNING CURRICULUM')
        self.assertContains(response, 'Inspect a new dataset')
        self.assertContains(response, '25 lessons')

    def test_free_career_lesson_uses_existing_learning_progress_route(self):
        call_command('seed_content', verbosity=0)
        lesson = Lesson.objects.get(career_path__slug='data-analyst', order=1)
        response = self.client.get(f'/learn/{lesson.course.slug}/{lesson.slug}/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, lesson.title)
