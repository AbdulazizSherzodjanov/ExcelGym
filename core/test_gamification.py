from datetime import date, datetime, timezone as dt_timezone

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
import json

from .gamification import award_xp, level_for_xp, local_activity_date, server_date, total_xp_for
from .models import Achievement, Category, Course, DailyChallenge, DailyChallengeCompletion, Difficulty, Exercise, ExerciseCategory, ExerciseDataset, ExerciseProgress, Lesson, UserProfile, UserStreak, XPTransaction


class GamificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='learner', password='StrongPass!2026')
        self.user.email = 'learner@example.com'
        self.user.save(update_fields=('email',))
        self.first_steps = Achievement.objects.get(code='first-steps')

    def test_level_boundaries_and_progress(self):
        self.assertEqual(level_for_xp(99)['name'], 'Beginner')
        self.assertEqual(level_for_xp(100)['name'], 'Apprentice')
        self.assertEqual(level_for_xp(299)['xp_to_next'], 1)
        self.assertEqual(level_for_xp(3000)['name'], 'Excel Master')

    def test_xp_is_idempotent_and_streak_counts_calendar_days_once(self):
        instant = datetime(2026, 7, 1, 10, tzinfo=dt_timezone.utc)
        first = award_xp(self.user, 'exercise', '42', 10, 'Completed exercise', instant)
        repeated = award_xp(self.user, 'exercise', '42', 10, 'Completed again', instant)
        self.assertTrue(first.created)
        self.assertFalse(repeated.created)
        self.assertEqual(total_xp_for(self.user), 10)
        self.assertEqual(UserStreak.objects.get(user=self.user).current_streak, 1)
        self.assertEqual(len(first.unlocked), 0)

    def test_first_steps_unlocks_after_completed_exercise(self):
        category = ExerciseCategory.objects.create(name='Formula', slug='formula', difficulty=Difficulty.BEGINNER)
        exercise = Exercise.objects.create(title='SUM', slug='sum', description='Add values', instructions='Use SUM', category=category)
        ExerciseProgress.objects.create(user=self.user, exercise=exercise, completed_at=datetime(2026, 7, 1, 10, tzinfo=dt_timezone.utc))
        result = award_xp(self.user, 'exercise', exercise.pk, 10, 'Completed exercise')
        self.assertEqual([row.achievement.code for row in result.unlocked], ['first-steps'])

    def test_streak_advances_consecutive_days_and_resets_after_gap(self):
        award_xp(self.user, 'lesson', 1, 5, 'Lesson one', datetime(2026, 7, 1, 10, tzinfo=dt_timezone.utc))
        award_xp(self.user, 'lesson', 2, 5, 'Lesson two', datetime(2026, 7, 2, 10, tzinfo=dt_timezone.utc))
        self.assertEqual(UserStreak.objects.get(user=self.user).current_streak, 2)
        award_xp(self.user, 'lesson', 3, 5, 'Lesson three', datetime(2026, 7, 4, 10, tzinfo=dt_timezone.utc))
        streak = UserStreak.objects.get(user=self.user)
        self.assertEqual(streak.current_streak, 1)
        self.assertEqual(streak.longest_streak, 2)

    def test_profile_timezone_maps_near_midnight_to_local_date(self):
        profile = self.user.profile
        profile.timezone = 'America/Los_Angeles'
        profile.save()
        instant = datetime(2026, 1, 2, 2, 0, tzinfo=dt_timezone.utc)
        self.assertEqual(local_activity_date(self.user, instant), date(2026, 1, 1))

    def test_dashboard_analytics_and_profile_privacy(self):
        self.client.force_login(self.user)
        dashboard = self.client.get(reverse('dashboard'))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, 'EXCEL SKILL LEVEL')
        self.assertEqual(self.client.get(reverse('analytics')).status_code, 200)
        self.assertEqual(self.client.get(reverse('public_profile', args=('learner',))).status_code, 404)
        profile = UserProfile.objects.get(user=self.user)
        profile.is_public = True
        profile.save()
        public = self.client.get(reverse('public_profile', args=('learner',)))
        self.assertEqual(public.status_code, 200)
        self.assertNotContains(public, self.user.email)

    def test_theme_selector_is_available_to_visitors_and_in_profile_menu(self):
        public = self.client.get(reverse('home'))
        self.assertContains(public, 'data-theme-choice="light"')
        self.assertContains(public, 'data-theme-choice="dark"')
        self.assertContains(public, 'data-theme-choice="system"')
        self.assertContains(public, "localStorage.getItem('excelgym-theme')")
        pricing = self.client.get(reverse('pricing'))
        self.assertEqual(pricing.status_code, 200)
        self.assertContains(pricing, 'data-theme-choice="light"')
        self.assertContains(pricing, 'completely free')
        self.assertNotContains(pricing, 'Choose monthly')
        self.client.force_login(self.user)
        dashboard = self.client.get(reverse('dashboard'))
        self.assertContains(dashboard, 'Open profile menu')
        self.assertContains(dashboard, 'data-theme-choice="system"')

    def test_leaderboard_aggregates_genuine_xp_and_respects_opt_out(self):
        award_xp(self.user, 'lesson', 1, 5, 'Completed lesson')
        hidden = User.objects.create_user(username='hidden', password='StrongPass!2026')
        award_xp(hidden, 'lesson', 2, 100, 'Completed lesson')
        hidden.profile.leaderboard_opt_out = True
        hidden.profile.save()
        response = self.client.get(reverse('leaderboard'), {'period': 'all-time'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'learner')
        self.assertNotContains(response, 'hidden')
        self.assertEqual(XPTransaction.objects.count(), 2)

    def test_daily_challenge_awards_once_after_correct_server_validated_submission(self):
        category = ExerciseCategory.objects.create(name='Daily formulas', slug='daily-formulas', difficulty=Difficulty.BEGINNER)
        exercise = Exercise.objects.create(
            title='Daily sum', slug='daily-sum', description='Add two values', instructions='Use a formula',
            category=category, is_published=True, expected_answers={'cells': [{'sheet': 'Sheet1', 'cell': 'A3', 'expected_value': 3, 'tolerance': 0, 'require_formula': True}]},
        )
        ExerciseDataset.objects.create(
            exercise=exercise,
            worksheet_configuration=[{'name': 'Sheet1', 'row_count': 4, 'column_count': 2}],
            initial_cell_values={'Sheet1': {'A1': 1, 'A2': 2, 'A3': ''}},
        )
        challenge = DailyChallenge.objects.create(date=server_date(), exercise=exercise)
        self.client.force_login(self.user)
        url = reverse('submit_exercise', args=(exercise.slug,)) + f'?challenge={challenge.pk}'
        payload = json.dumps({'answers': {'Sheet1': {'A3': '=A1+A2'}}})
        first = self.client.post(url, data=payload, content_type='application/json')
        second = self.client.post(url, data=payload, content_type='application/json')
        self.assertEqual(first.json()['status'], 'correct')
        self.assertEqual(second.json()['points_awarded'], 0)
        self.assertEqual(DailyChallengeCompletion.objects.filter(user=self.user, challenge=challenge).count(), 1)
        self.assertEqual(total_xp_for(self.user), 35)

    def test_lesson_completion_awards_five_xp_only_once(self):
        category = Category.objects.create(name='Learning', slug='learning')
        course = Course.objects.create(title='Excel basics', slug='excel-basics', description='Basics', category=category, is_published=True)
        lesson = Lesson.objects.create(course=course, title='Cells', slug='cells', introduction='Cells', content='Cells are grid units.')
        self.client.force_login(self.user)
        url = reverse('complete_lesson', args=(course.slug, lesson.slug))
        self.client.post(url)
        self.client.post(url)
        self.assertEqual(total_xp_for(self.user), 5)
        self.assertEqual(XPTransaction.objects.filter(user=self.user, source_type='lesson').count(), 1)

    def test_global_navigation_and_profile_dropdown_for_authenticated_user(self):
        response = self.client.get(reverse('course_catalogue'))
        self.assertContains(response, 'Learn')
        self.assertContains(response, 'Practice')
        self.assertContains(response, 'Challenges')
        self.assertContains(response, 'Career Paths')
        self.assertContains(response, 'Simulations')
        self.assertContains(response, 'Leaderboard')
        self.assertNotContains(response, '>Pricing<')
        self.assertNotContains(response, 'profile-menu')
        self.client.force_login(self.user)
        response = self.client.get(reverse('course_catalogue'))
        self.assertContains(response, 'profile-menu')
        self.assertContains(response, 'Open profile menu')
        self.assertContains(response, reverse('profile'))
        self.assertContains(response, reverse('profile_settings'))
        self.assertContains(response, 'Log out')
        self.assertContains(response, 'site.js')

    def test_private_profile_page_requires_login_and_uses_real_xp(self):
        self.assertEqual(self.client.get(reverse('profile')).status_code, 302)
        award_xp(self.user, 'lesson', 999, 5, 'Completed a real lesson')
        self.client.force_login(self.user)
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['xp'], 5)
        self.assertContains(response, 'Completed a real lesson')
        self.assertContains(response, 'Locked')
        self.assertEqual(self.client.get(reverse('password_change')).status_code, 200)
        self.assertEqual(self.client.get(reverse('subscription_management')).status_code, 302)

    def test_profile_settings_edits_username_display_name_and_visibility(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('profile_settings'), {
            'username': 'excel_learner', 'display_name': 'Excel Learner', 'timezone': 'Europe/Berlin',
            'is_public': 'on', 'leaderboard_opt_out': '',
        })
        self.assertRedirects(response, reverse('profile'))
        self.user.refresh_from_db()
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.username, 'excel_learner')
        self.assertEqual(self.user.first_name, 'Excel Learner')
        self.assertTrue(self.user.profile.is_public)
        self.assertEqual(self.client.get(reverse('public_profile', args=('excel_learner',))).status_code, 200)

    def test_dashboard_redesign_shows_real_metrics_without_xp_ledger(self):
        award_xp(self.user, 'lesson', 123, 5, 'Lesson reward')
        self.client.force_login(self.user)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['total_xp'], 5)
        self.assertContains(response, 'CONTINUE LEARNING')
        self.assertContains(response, 'Recent exercises')
        self.assertNotContains(response, 'XP LEDGER')

