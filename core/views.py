# core/views.py
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.contrib import messages
from .models import Champion, Build, Summoner, Comment, ForumPost, UserProfile
from .forms import RegisterForm, CommentForm, ForumPostForm


def index(request):
    """Strona główna: Wyszukiwarka graczy i bohaterów Deadlock oraz Ranking i Statystyki."""
    query = request.GET.get('q', '').strip()
    role_filter = request.GET.get('role', '').upper()
    wr_filter = request.GET.get('wr', '')

    if query:
        summoner_match = Summoner.objects.filter(name__iexact=query).first()
        if summoner_match:
            return redirect('summoner_detail', pk=summoner_match.pk)

    champions = Champion.objects.all()

    if query:
        champions = champions.filter(name__icontains=query)

    if role_filter in dict(Champion.ROLE_CHOICES):
        champions = champions.filter(role=role_filter)

    if wr_filter == 'gt55':
        champions = champions.filter(winrate__gt=55.0)
    elif wr_filter == '45to54':
        champions = champions.filter(winrate__gte=45.0, winrate__lte=55.0)
    elif wr_filter == 'lt45':
        champions = champions.filter(winrate__lt=45.0)

    summoners = Summoner.objects.all()[:6]

    context = {
        'champions': champions,
        'summoners': summoners,
        'selected_role': role_filter,
        'selected_wr': wr_filter,
        'query': query,
        'roles': Champion.ROLE_CHOICES,
    }
    return render(request, 'core/index.html', context)


def champion_detail(request, pk):
    """Profil bohatera Deadlock, sugerowane buildy (kolejność kupna, WR%, sugestie) i komentarze."""
    champion = get_object_or_404(Champion, pk=pk)
    builds = champion.builds.prefetch_related('items', 'comments__author').all()
    form = CommentForm()

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')
        build_id = request.POST.get('build_id')
        target_build = get_object_or_404(Build, pk=build_id, champion=champion)
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.author = request.user
            comment.build = target_build
            comment.save()
            messages.success(request, "Twój komentarz pod buildem został dodany.")
            return redirect('champion_detail', pk=champion.pk)

    return render(request, 'core/champion_detail.html', {
        'champion': champion,
        'builds': builds,
        'form': form,
    })


def summoner_detail(request, pk):
    """Profil gracza, podgląd statystyk meczowych i komentarze na profilu."""
    summoner = get_object_or_404(Summoner, pk=pk)
    comments = summoner.comments.select_related('author').all()
    form = CommentForm()

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.author = request.user
            comment.summoner = summoner
            comment.save()
            messages.success(request, "Dodano komentarz na profilu gracza.")
            return redirect('summoner_detail', pk=summoner.pk)

    return render(request, 'core/summoner_detail.html', {
        'summoner': summoner,
        'comments': comments,
        'form': form,
    })


@login_required
def edit_comment(request, pk):
    """Edycja własnego komentarza lub moderacja przez administratora."""
    comment = get_object_or_404(Comment, pk=pk)
    if comment.author != request.user and not request.user.is_staff:
        return HttpResponseForbidden("Brak uprawnień do edycji tego komentarza.")

    form = CommentForm(request.POST or None, instance=comment)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Komentarz został zaktualizowany.")
        if comment.build:
            return redirect('champion_detail', pk=comment.build.champion.pk)
        return redirect('summoner_detail', pk=comment.summoner.pk)

    return render(request, 'core/edit_item.html', {
        'form': form,
        'title': 'Edytuj komentarz'
    })


@login_required
def delete_comment(request, pk):
    """Usuwanie własnego komentarza lub moderacja przez administratora."""
    comment = get_object_or_404(Comment, pk=pk)
    if comment.author != request.user and not request.user.is_staff:
        return HttpResponseForbidden("Brak uprawnień do usunięcia tego komentarza.")

    if request.method == 'POST':
        redirect_to_champ = comment.build.champion.pk if comment.build else None
        redirect_to_summoner = comment.summoner.pk if comment.summoner else None
        comment.delete()
        messages.info(request, "Komentarz został usunięty.")
        if redirect_to_champ:
            return redirect('champion_detail', pk=redirect_to_champ)
        return redirect('summoner_detail', pk=redirect_to_summoner)

    return redirect('index')


def forum_list(request):
    """Sekcja dyskusyjna / Forum poświęcone bohaterom i taktykom Deadlock."""
    posts = ForumPost.objects.select_related('author', 'champion').all()
    form = ForumPostForm()

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')
        form = ForumPostForm(request.POST)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            messages.success(request, "Nowy wątek został opublikowany na forum.")
            return redirect('forum_list')

    return render(request, 'core/forum.html', {
        'posts': posts,
        'form': form,
    })


@login_required
def edit_forum_post(request, pk):
    """Edycja własnego wpisu na forum."""
    post = get_object_or_404(ForumPost, pk=pk)
    if post.author != request.user and not request.user.is_staff:
        return HttpResponseForbidden("Brak uprawnień do edycji tego wpisu.")

    form = ForumPostForm(request.POST or None, instance=post)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Wpis na forum został zaktualizowany.")
        return redirect('forum_list')

    return render(request, 'core/edit_item.html', {
        'form': form,
        'title': 'Edytuj wpis na forum'
    })


@login_required
def delete_forum_post(request, pk):
    """Usuwanie własnego wpisu na forum."""
    post = get_object_or_404(ForumPost, pk=pk)
    if post.author != request.user and not request.user.is_staff:
        return HttpResponseForbidden("Brak uprawnień do usunięcia tego wpisu.")

    if request.method == 'POST':
        post.delete()
        messages.info(request, "Wpis na forum został usunięty.")
    return redirect('forum_list')


def register_view(request):
    """Rejestracja nowego konta z hashowaniem PBKDF2 i utworzeniem 14-dniowej sesji."""
    if request.user.is_authenticated:
        return redirect('index')

    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        UserProfile.objects.create(user=user)
        login(request, user)
        messages.success(request, f"Konto {user.username} zostało utworzone. Sesja ważna przez 14 dni.")
        return redirect('index')

    return render(request, 'core/register.html', {'form': form})