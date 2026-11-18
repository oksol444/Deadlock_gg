import logging
import time

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Max, Prefetch, Q
from django.http import Http404, HttpResponseForbidden
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .accounts import (activation_days, activation_token, awaiting_confirmation,
                       send_activation_email, user_from_uid)
from .forms import CommentForm, ForumPostForm, ForumReplyForm, RegisterForm, ResendActivationForm
from .models import (Build, BuildRating, Champion, Comment, ForumPost, ForumReply,
                     Reaction, Summoner, UserProfile)

logger = logging.getLogger(__name__)
RESEND_COOLDOWN_SECONDS = 60

CHAMPIONS_PER_PAGE = 15
BUILDS_PER_PAGE = 3
COMMENTS_PER_PAGE = 10
POSTS_PER_PAGE = 10
REPLIES_PER_PAGE = 10
PREVIEW_COMMENTS = 3

# Modele, na które można reagować emoji (nazwa w URL -> model)
REACTABLE_MODELS = {
    'comment': Comment,
    'post': ForumPost,
    'reply': ForumReply,
}


# ---------------------------------------------------------------------------
# Pomocnicze
# ---------------------------------------------------------------------------

def paginate(request, queryset, per_page, param='page'):
    """Zwraca stronę wyników; nieprawidłowy numer strony -> pierwsza/ostatnia strona."""
    paginator = Paginator(queryset, per_page)
    page = paginator.get_page(request.GET.get(param))
    page.param = param
    page.elided_range = list(paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1))
    return page


def attach_reactions(objects, user):
    """Dokleja do obiektów listę `reaction_list` (emoji, liczba, czy zareagowałem) – 2 zapytania łącznie."""
    objects = list(objects)
    if not objects:
        return objects
    ct = ContentType.objects.get_for_model(objects[0])
    ids = [o.pk for o in objects]
    counts = {}
    for row in (Reaction.objects.filter(content_type=ct, object_id__in=ids)
                .values('object_id', 'kind').annotate(n=Count('id'))):
        counts[(row['object_id'], row['kind'])] = row['n']
    mine = set()
    if user.is_authenticated:
        mine = set(Reaction.objects.filter(content_type=ct, object_id__in=ids, user=user)
                   .values_list('object_id', 'kind'))
    type_name = next(k for k, m in REACTABLE_MODELS.items() if m is type(objects[0]))
    for obj in objects:
        obj.reaction_type = type_name
        obj.reaction_list = [
            {
                'kind': kind,
                'emoji': emoji,
                'count': counts.get((obj.pk, kind), 0),
                'mine': (obj.pk, kind) in mine,
            }
            for kind, emoji in Reaction.KIND_CHOICES
        ]
    return objects


def can_modify(user, obj):
    return obj.author_id == user.id or user.is_staff


def safe_next(request, fallback):
    target = request.POST.get('next') or request.GET.get('next')
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                   require_https=request.is_secure()):
        return target
    return fallback


def comment_target_url(comment):
    if comment.build_id:
        return reverse('build_detail', args=[comment.build_id])
    return reverse('summoner_detail', args=[comment.summoner_id])


def builds_with_stats(queryset):
    return queryset.annotate(
        avg_rating=Avg('ratings__score'),
        rating_count=Count('ratings', distinct=True),
        comment_count=Count('comments', distinct=True),
    )


# ---------------------------------------------------------------------------
# Strona główna, bohaterowie, buildy, gracze
# ---------------------------------------------------------------------------

def index(request):
    """Strona główna: wyszukiwarka graczy i bohaterów oraz ranking bohaterów."""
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

    page = paginate(request, champions, CHAMPIONS_PER_PAGE)
    last_sync = Champion.objects.aggregate(t=Max('synced_at'))['t']

    return render(request, 'core/index.html', {
        'page_obj': page,
        'champions': page.object_list,
        'total_champions': page.paginator.count,
        'summoners': Summoner.objects.select_related('main_champion')[:8],
        'selected_role': role_filter,
        'selected_wr': wr_filter,
        'query': query,
        'roles': Champion.ROLE_CHOICES,
        'last_sync': last_sync,
    })


def champion_detail(request, pk):
    """Profil bohatera z buildami (paginacja), ocenami i podglądem najnowszych komentarzy."""
    champion = get_object_or_404(Champion, pk=pk)
    builds = builds_with_stats(champion.builds.all()).prefetch_related(
        'items',
        Prefetch('comments',
                 queryset=Comment.objects.select_related('author').order_by('-created_at')[:PREVIEW_COMMENTS],
                 to_attr='latest_comments'),
    ).order_by('-favorites', '-created_at')
    page = paginate(request, builds, BUILDS_PER_PAGE)
    builds_on_page = list(page.object_list)

    my_ratings = {}
    if request.user.is_authenticated:
        my_ratings = dict(BuildRating.objects.filter(user=request.user, build__in=builds_on_page)
                          .values_list('build_id', 'score'))
    for build in builds_on_page:
        build.my_rating = my_ratings.get(build.pk)
        attach_reactions(build.latest_comments, request.user)

    return render(request, 'core/champion_detail.html', {
        'champion': champion,
        'builds': builds_on_page,
        'page_obj': page,
        'form': CommentForm(),
        'stars': range(1, 6),
    })


def build_detail(request, pk):
    """Szczegóły buildu: ocena 1-5, wszystkie komentarze (paginacja) i reakcje."""
    build = get_object_or_404(builds_with_stats(Build.objects.select_related('champion')), pk=pk)
    form = CommentForm()

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.author = request.user
            comment.build = build
            comment.save()
            messages.success(request, "Twój komentarz pod buildem został dodany.")
            return redirect('build_detail', pk=build.pk)

    page = paginate(request, build.comments.select_related('author'), COMMENTS_PER_PAGE)
    comments = attach_reactions(page.object_list, request.user)
    my_rating = None
    if request.user.is_authenticated:
        my_rating = BuildRating.objects.filter(build=build, user=request.user).values_list('score', flat=True).first()

    return render(request, 'core/build_detail.html', {
        'build': build,
        'comments': comments,
        'page_obj': page,
        'form': form,
        'my_rating': my_rating,
        'stars': range(1, 6),
    })


@login_required
@require_POST
def rate_build(request, pk):
    """Dodaje/zmienia ocenę buildu (1-5). Wartość 0 usuwa ocenę."""
    build = get_object_or_404(Build, pk=pk)
    try:
        score = int(request.POST.get('score', ''))
    except ValueError:
        score = -1

    if score == 0:
        BuildRating.objects.filter(build=build, user=request.user).delete()
        messages.info(request, "Usunięto Twoją ocenę buildu.")
    elif 1 <= score <= 5:
        BuildRating.objects.update_or_create(build=build, user=request.user, defaults={'score': score})
        messages.success(request, f"Oceniono build na {score}/5 ★.")
    else:
        messages.error(request, "Ocena musi być liczbą od 1 do 5.")
    return redirect(safe_next(request, reverse('build_detail', args=[build.pk])))


def summoner_detail(request, pk):
    """Profil gracza, statystyki meczowe z API i komentarze (paginacja)."""
    summoner = get_object_or_404(Summoner.objects.select_related('main_champion'), pk=pk)
    form = CommentForm()

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.author = request.user
            comment.summoner = summoner
            comment.save()
            messages.success(request, "Dodano komentarz na profilu gracza.")
            return redirect('summoner_detail', pk=summoner.pk)

    page = paginate(request, summoner.comments.select_related('author'), COMMENTS_PER_PAGE)
    return render(request, 'core/summoner_detail.html', {
        'summoner': summoner,
        'comments': attach_reactions(page.object_list, request.user),
        'page_obj': page,
        'form': form,
    })


# ---------------------------------------------------------------------------
# Komentarze
# ---------------------------------------------------------------------------

@login_required
def edit_comment(request, pk):
    """Edycja własnego komentarza lub moderacja przez administratora."""
    comment = get_object_or_404(Comment, pk=pk)
    if not can_modify(request.user, comment):
        return HttpResponseForbidden("Brak uprawnień do edycji tego komentarza.")

    form = CommentForm(request.POST or None, instance=comment)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Komentarz został zaktualizowany.")
        return redirect(comment_target_url(comment))

    return render(request, 'core/edit_item.html', {'form': form, 'title': 'Edytuj komentarz'})


@login_required
@require_POST
def delete_comment(request, pk):
    """Usuwanie własnego komentarza lub moderacja przez administratora."""
    comment = get_object_or_404(Comment, pk=pk)
    if not can_modify(request.user, comment):
        return HttpResponseForbidden("Brak uprawnień do usunięcia tego komentarza.")
    target = comment_target_url(comment)
    comment.delete()
    messages.info(request, "Komentarz został usunięty.")
    return redirect(safe_next(request, target))


# ---------------------------------------------------------------------------
# Forum: wątki i odpowiedzi
# ---------------------------------------------------------------------------

def forum_list(request):
    """Lista wątków forum (paginacja, wyszukiwanie, filtr bohatera) + tworzenie wątku."""
    query = request.GET.get('q', '').strip()
    champion_filter = request.GET.get('champion', '')

    posts = (ForumPost.objects.select_related('author', 'champion')
             .annotate(reply_count=Count('replies'), last_reply_at=Max('replies__created_at'))
             .order_by('-created_at'))
    if query:
        posts = posts.filter(Q(title__icontains=query) | Q(content__icontains=query))
    if champion_filter.isdigit():
        posts = posts.filter(champion_id=int(champion_filter))

    form = ForumPostForm()
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')
        form = ForumPostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            messages.success(request, "Nowy wątek został opublikowany na forum.")
            return redirect('forum_detail', pk=post.pk)

    page = paginate(request, posts, POSTS_PER_PAGE)
    return render(request, 'core/forum.html', {
        'posts': attach_reactions(page.object_list, request.user),
        'page_obj': page,
        'form': form,
        'query': query,
        'champion_filter': champion_filter,
        'champions': Champion.objects.order_by('name').only('id', 'name'),
    })


def forum_detail(request, pk):
    """Wątek forum z odpowiedziami (paginacja) i formularzem odpowiedzi."""
    post = get_object_or_404(ForumPost.objects.select_related('author', 'champion'), pk=pk)
    form = ForumReplyForm()

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        form = ForumReplyForm(request.POST, request.FILES)
        if form.is_valid():
            reply = form.save(commit=False)
            reply.author = request.user
            reply.post = post
            reply.save()
            messages.success(request, "Dodano odpowiedź w wątku.")
            # przejdź na ostatnią stronę, gdzie jest nowa odpowiedź
            last_page = Paginator(post.replies.all(), REPLIES_PER_PAGE).num_pages
            return redirect(f"{reverse('forum_detail', args=[post.pk])}?page={last_page}#reply-{reply.pk}")

    page = paginate(request, post.replies.select_related('author'), REPLIES_PER_PAGE)
    attach_reactions([post], request.user)
    return render(request, 'core/forum_detail.html', {
        'post': post,
        'replies': attach_reactions(page.object_list, request.user),
        'page_obj': page,
        'form': form,
    })


@login_required
def edit_forum_post(request, pk):
    """Edycja własnego wpisu na forum."""
    post = get_object_or_404(ForumPost, pk=pk)
    if not can_modify(request.user, post):
        return HttpResponseForbidden("Brak uprawnień do edycji tego wpisu.")

    form = ForumPostForm(request.POST or None, request.FILES or None, instance=post)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Wpis na forum został zaktualizowany.")
        return redirect('forum_detail', pk=post.pk)

    return render(request, 'core/edit_item.html', {'form': form, 'title': 'Edytuj wpis na forum'})


@login_required
@require_POST
def delete_forum_post(request, pk):
    """Usuwanie własnego wpisu na forum (razem z odpowiedziami)."""
    post = get_object_or_404(ForumPost, pk=pk)
    if not can_modify(request.user, post):
        return HttpResponseForbidden("Brak uprawnień do usunięcia tego wpisu.")
    post.delete()
    messages.info(request, "Wpis na forum został usunięty.")
    return redirect('forum_list')


@login_required
def edit_forum_reply(request, pk):
    reply = get_object_or_404(ForumReply, pk=pk)
    if not can_modify(request.user, reply):
        return HttpResponseForbidden("Brak uprawnień do edycji tej odpowiedzi.")

    form = ForumReplyForm(request.POST or None, request.FILES or None, instance=reply)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Odpowiedź została zaktualizowana.")
        return redirect('forum_detail', pk=reply.post_id)

    return render(request, 'core/edit_item.html', {'form': form, 'title': 'Edytuj odpowiedź'})


@login_required
@require_POST
def delete_forum_reply(request, pk):
    reply = get_object_or_404(ForumReply, pk=pk)
    if not can_modify(request.user, reply):
        return HttpResponseForbidden("Brak uprawnień do usunięcia tej odpowiedzi.")
    post_id = reply.post_id
    reply.delete()
    messages.info(request, "Odpowiedź została usunięta.")
    return redirect(safe_next(request, reverse('forum_detail', args=[post_id])))


# ---------------------------------------------------------------------------
# Reakcje
# ---------------------------------------------------------------------------

@login_required
@require_POST
def toggle_reaction(request, target, pk, kind):
    """Dodaje lub cofa reakcję emoji (komentarz / wątek / odpowiedź)."""
    model = REACTABLE_MODELS.get(target)
    if model is None or kind not in Reaction.EMOJI:
        raise Http404("Nieznany typ reakcji.")
    obj = get_object_or_404(model, pk=pk)
    ct = ContentType.objects.get_for_model(model)

    reaction, created = Reaction.objects.get_or_create(
        user=request.user, content_type=ct, object_id=obj.pk, kind=kind,
    )
    if not created:
        reaction.delete()

    if target == 'comment':
        fallback = comment_target_url(obj)
    elif target == 'post':
        fallback = reverse('forum_detail', args=[obj.pk])
    else:
        fallback = reverse('forum_detail', args=[obj.post_id])
    return redirect(safe_next(request, fallback))


# ---------------------------------------------------------------------------
# Rejestracja
# ---------------------------------------------------------------------------

def _send_activation(request, user):
    """Wysyła link aktywacyjny; błąd serwera poczty nie przerywa rejestracji."""
    try:
        send_activation_email(request, user)
        return True
    except Exception:
        logger.exception("Nie udało się wysłać e-maila aktywacyjnego do użytkownika %s", user.pk)
        return False


def register_view(request):
    """Rejestracja: hasło sprawdzane walidatorami, konto aktywne dopiero po potwierdzeniu e-maila."""
    if request.user.is_authenticated:
        return redirect('index')

    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save(commit=False)
        user.is_active = False  # nie można się zalogować przed kliknięciem linku z e-maila
        user.save()
        UserProfile.objects.update_or_create(user=user, defaults={'email_confirmed': False})
        if not _send_activation(request, user):
            messages.error(request, "Konto zostało utworzone, ale nie udało się wysłać e-maila. "
                                    "Spróbuj wysłać link ponownie za chwilę.")
        request.session['activation_email'] = user.email
        return redirect('activation_sent')

    return render(request, 'core/register.html', {'form': form})


def activation_sent(request):
    return render(request, 'core/activation_sent.html', {
        'email': request.session.get('activation_email'),
        'days': activation_days(),
    })


def activate_account(request, uidb64, token):
    """Link z e-maila: potwierdza adres i aktywuje konto."""
    user = user_from_uid(uidb64)
    if user is not None and awaiting_confirmation(user) and activation_token.check_token(user, token):
        user.is_active = True
        user.save(update_fields=['is_active'])
        user.profile.email_confirmed = True
        user.profile.save(update_fields=['email_confirmed'])
        request.session.pop('activation_email', None)
        messages.success(request, "Adres e-mail został potwierdzony. Możesz się zalogować.")
        return redirect('login')
    if user is not None and not awaiting_confirmation(user) and user.is_active:
        messages.info(request, "To konto jest już aktywne. Zaloguj się.")
        return redirect('login')
    messages.error(request, "Link aktywacyjny jest nieprawidłowy albo wygasł. Wyślij nowy link poniżej.")
    return redirect('resend_activation')


def resend_activation(request):
    """Ponowne wysłanie linku. Odpowiedź jest zawsze taka sama - nie zdradza, czy konto istnieje."""
    form = ResendActivationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        last = request.session.get('activation_resent_at', 0)
        if time.time() - last < RESEND_COOLDOWN_SECONDS:
            messages.error(request, "Odczekaj minutę przed wysłaniem kolejnego linku.")
            return redirect('resend_activation')
        request.session['activation_resent_at'] = time.time()
        for user in User.objects.filter(email__iexact=form.cleaned_data['email'], is_active=False,
                                        profile__email_confirmed=False):
            _send_activation(request, user)  # konta zablokowane przez admina nie dostaną linku
        request.session['activation_email'] = form.cleaned_data['email']
        messages.info(request, "Jeśli konto z tym adresem czeka na aktywację, wysłaliśmy nowy link.")
        return redirect('activation_sent')
    return render(request, 'core/resend_activation.html', {'form': form})
