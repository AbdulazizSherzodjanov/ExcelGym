from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import UserProfile


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('first_name', 'email', 'username', 'password1', 'password2')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name'].strip()
        if commit:
            user.save()
        return user


class ProfileSettingsForm(forms.Form):
    username = forms.CharField(max_length=150)
    display_name = forms.CharField(max_length=150, required=False, label='Display name')
    TIMEZONES = (
        ('UTC', 'UTC'), ('Europe/Berlin', 'Europe/Berlin'), ('Europe/London', 'Europe/London'),
        ('America/New_York', 'America/New York'), ('America/Los_Angeles', 'America/Los Angeles'),
        ('Asia/Tashkent', 'Asia/Tashkent'), ('Asia/Tokyo', 'Asia/Tokyo'), ('Australia/Sydney', 'Australia/Sydney'),
    )
    timezone = forms.ChoiceField(choices=TIMEZONES)

    is_public = forms.BooleanField(required=False, label='Make my profile public')
    leaderboard_opt_out = forms.BooleanField(required=False, label='Hide me from the leaderboard')

    def __init__(self, *args, user, profile, **kwargs):
        self.user = user
        self.profile = profile
        initial = kwargs.pop('initial', {})
        initial.update({
            'username': user.username,
            'display_name': user.first_name,
            'timezone': profile.timezone,
            'is_public': profile.is_public,
            'leaderboard_opt_out': profile.leaderboard_opt_out,
        })
        super().__init__(*args, initial=initial, **kwargs)

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if User.objects.filter(username__iexact=username).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError('That username is already in use.')
        return username

    def clean_timezone(self):
        value = self.cleaned_data['timezone']
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise forms.ValidationError('Select a valid timezone.') from exc
        return value

    def save(self):
        self.user.username = self.cleaned_data['username']
        self.user.first_name = self.cleaned_data['display_name'].strip()
        self.user.save(update_fields=('username', 'first_name'))
        self.profile.timezone = self.cleaned_data['timezone']
        self.profile.is_public = self.cleaned_data['is_public']
        self.profile.leaderboard_opt_out = self.cleaned_data['leaderboard_opt_out']
        self.profile.save(update_fields=('timezone', 'is_public', 'leaderboard_opt_out', 'updated_at'))
        return self.profile
