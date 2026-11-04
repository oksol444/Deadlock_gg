# core/forms.py
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import Comment, ForumPost, ForumReply


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True, label="Adres e-mail")

    class Meta:
        model = User
        fields = ('username', 'email')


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
        fields = ('title', 'champion', 'content')
        widgets = {
            'content': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Opisz taktykę na linii, rotację po Urnę Dusz lub pytanie o bohatera...'
            })
        }

class ForumReplyForm(forms.ModelForm):
    class Meta:
        model = ForumReply
        fields = ('content',)
        labels = {'content': 'Odpowiedź'}
        widgets = {
            'content': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Napisz odpowiedź w tym wątku...'
            })
        }
