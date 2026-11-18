# core/forms.py
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import Comment, ForumPost, ForumReply

IMAGE_WIDGET = forms.ClearableFileInput(attrs={'accept': 'image/jpeg,image/png,image/gif,image/webp'})


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True, label="Adres e-mail",
                             help_text="Wyślemy na niego link potwierdzający założenie konta.")

    class Meta:
        model = User
        fields = ('username', 'email')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Konto z tym adresem e-mail już istnieje.")
        return email


class ResendActivationForm(forms.Form):
    email = forms.EmailField(label="Adres e-mail podany przy rejestracji")


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ('content',)
        widgets = {
            'content': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Dodaj swoją opinię o tym buildzie lub graczu Deadlock...'
            })
        }


class ForumPostForm(forms.ModelForm):
    class Meta:
        model = ForumPost
        fields = ('title', 'champion', 'content', 'image')
        widgets = {
            'content': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Opisz taktykę na linii, rotację po Urnę Dusz lub pytanie o bohatera...'
            }),
            'image': IMAGE_WIDGET,
        }

class ForumReplyForm(forms.ModelForm):
    class Meta:
        model = ForumReply
        fields = ('content', 'image')
        labels = {'content': 'Odpowiedź'}
        widgets = {
            'content': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Napisz odpowiedź w tym wątku...'
            }),
            'image': IMAGE_WIDGET,
        }
