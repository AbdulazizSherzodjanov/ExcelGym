from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from .models import AccessLevel, Category, Course, Difficulty, Lesson, LessonProgress, Subscription


class PhaseOneFlowTests(TestCase):
    def test_landing_page_renders(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Make Excel your')

    def test_register_creates_user_and_signs_them_in(self):
        response = self.client.post(reverse('register'), {
            'first_name': 'Alex', 'email': 'ALEX@example.com', 'username': 'alex',
            'password1': 'StrongPass!2026', 'password2': 'StrongPass!2026',
        })
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(User.objects.filter(username='alex', email='alex@example.com').exists())
        self.assertContains(self.client.get(reverse('dashboard')), 'Welcome, Alex')

    def test_email_must_be_unique(self):
        User.objects.create_user(username='first', email='same@example.com', password='StrongPass!2026')
        response = self.client.post(reverse('register'), {
            'first_name': 'Alex', 'email': 'SAME@example.com', 'username': 'second',
            'password1': 'StrongPass!2026', 'password2': 'StrongPass!2026',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(email__iexact='same@example.com').count(), 1)

    def test_dashboard_requires_login_and_login_works(self):
        response = self.client.get(reverse('dashboard'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('dashboard')}")
        User.objects.create_user(username='alex', email='alex@example.com', password='StrongPass!2026')
        response = self.client.post(reverse('login'), {'username': 'alex', 'password': 'StrongPass!2026'})
        self.assertRedirects(response, reverse('dashboard'))
        self.assertContains(self.client.get(reverse('dashboard')), 'Welcome')


class LearningSystemTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Foundations', slug='foundations')
        self.course = Course.objects.create(
            title='Excel Foundations', slug='excel-foundations', description='Start with Excel basics.',
            category=self.category, difficulty=Difficulty.BEGINNER, is_published=True,
        )
        self.lesson_one = Lesson.objects.create(
            course=self.course, title='Cell references', slug='cell-references', order=1,
            introduction='Learn cell addresses.', content='A1 is the first cell.',
            learning_objectives=['Read a cell address.'], formula_examples=[{
                'title': 'Add values', 'description': 'Add two cells.', 'formula': '=SUM(A1:A2)',
            }],
        )
        self.lesson_two = Lesson.objects.create(
            course=self.course, title='SUM', slug='sum', order=2, access_level='pro',
            introduction='Add values.', content='SUM adds numbers in a range.',
        )
        self.pro_course = Course.objects.create(
            title='Advanced analysis', slug='advanced-analysis', description='Advanced Excel.',
            category=self.category, difficulty=Difficulty.ADVANCED, access_level='pro',
            is_published=True,
        )
        self.pro_lesson = Lesson.objects.create(
            course=self.pro_course, title='Pivot Tables', slug='pivot-tables', order=1,
            introduction='Summarize data.', content='Group source data into useful summaries.',
        )
        self.hidden_course = Course.objects.create(
            title='Draft course', slug='draft-course', description='Not published.',
            category=self.category, is_published=False,
        )
        self.hidden_lesson = Lesson.objects.create(
            course=self.hidden_course, title='Draft lesson', slug='draft-lesson', order=1,
            introduction='Draft.', content='Draft content.',
        )
        self.user = User.objects.create_user(username='learner', password='StrongPass!2026')

    def test_catalogue_lists_only_published_courses_and_filters(self):
        response = self.client.get(reverse('course_catalogue'), {'difficulty': 'beginner', 'category': 'foundations', 'q': 'Excel'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Excel Foundations')
        self.assertNotContains(response, 'Draft course')
        self.assertNotContains(response, 'Advanced analysis')

    def test_course_detail_shows_lessons_without_access_tiers(self):
        response = self.client.get(reverse('course_detail', args=(self.course.slug,)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cell references')
        self.assertContains(response, 'SUM')
        self.assertNotContains(response, 'PRO COURSE')
        self.assertEqual(response.context['completion_percent'], 0)

    def test_lesson_navigation_content_and_access_logging(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('lesson_detail', args=(self.course.slug, self.lesson_one.slug)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '=SUM(A1:A2)')
        self.assertIsNone(response.context['previous_lesson'])
        self.assertEqual(response.context['next_lesson'], self.lesson_two)
        self.assertEqual(LessonProgress.objects.filter(user=self.user, lesson=self.lesson_one).count(), 1)

    def test_completion_is_login_required_and_idempotent(self):
        complete_url = reverse('complete_lesson', args=(self.course.slug, self.lesson_one.slug))
        response = self.client.post(complete_url)
        self.assertRedirects(response, f"{reverse('login')}?next={complete_url}")
        self.client.force_login(self.user)
        self.client.post(complete_url)
        first_completion = LessonProgress.objects.get(user=self.user, lesson=self.lesson_one).completed_at
        self.client.post(complete_url)
        progress = LessonProgress.objects.get(user=self.user, lesson=self.lesson_one)
        self.assertEqual(LessonProgress.objects.filter(user=self.user, lesson=self.lesson_one).count(), 1)
        self.assertEqual(progress.completed_at, first_completion)
        response = self.client.get(reverse('course_detail', args=(self.course.slug,)))
        self.assertEqual(response.context['completion_percent'], 50)

    def test_all_published_lessons_are_available_without_subscription(self):
        response = self.client.get(reverse('lesson_detail', args=(self.course.slug, self.lesson_two.slug)))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['is_locked'])
        self.assertContains(response, 'SUM adds numbers in a range.')
        self.client.force_login(self.user)
        response = self.client.get(reverse('lesson_detail', args=(self.pro_course.slug, self.pro_lesson.slug)))
        self.assertFalse(response.context['is_locked'])
        self.assertContains(response, 'Group source data into useful summaries.')

    def test_subscription_status_never_changes_content_access(self):
        Subscription.objects.create(user=self.user, status=Subscription.Status.ACTIVE)
        self.client.force_login(self.user)
        response = self.client.get(reverse('lesson_detail', args=(self.pro_course.slug, self.pro_lesson.slug)))
        self.assertFalse(response.context['is_locked'])
        self.assertContains(response, 'Group source data into useful summaries.')
        Subscription.objects.filter(user=self.user).update(current_period_end=timezone.now() - timedelta(days=1))
        response = self.client.get(reverse('lesson_detail', args=(self.pro_course.slug, self.pro_lesson.slug)))
        self.assertFalse(response.context['is_locked'])
        self.assertContains(response, 'Group source data into useful summaries.')

    def test_unpublished_course_and_lessons_are_hidden(self):
        self.assertEqual(self.client.get(reverse('course_catalogue')).status_code, 200)
        self.assertEqual(self.client.get(reverse('course_detail', args=(self.hidden_course.slug,))).status_code, 404)
        self.assertEqual(self.client.get(reverse('lesson_detail', args=(self.hidden_course.slug, self.hidden_lesson.slug))).status_code, 404)

    def test_dashboard_shows_continue_and_progress(self):
        LessonProgress.objects.create(user=self.user, lesson=self.lesson_one, completed_at=timezone.now())
        LessonProgress.objects.create(user=self.user, lesson=self.lesson_two)
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CONTINUE LEARNING')
        self.assertContains(response, 'SUM')
        self.assertContains(response, '50%')
        self.assertContains(response, 'Cell references')
