# core/admin.py
from django.contrib import admin
from .login_limit import RateLimitedAdminAuthenticationForm, lock_status, unlock
from .models import (Build, BuildRating, Champion, Comment, ForumPost, ForumReply, Item,
                     AuthEvent, LoginAttempt, Reaction, Summoner, UserProfile, UserSession)

# Ten sam limit prób obowiązuje przy logowaniu do /admin/
admin.site.login_form = RateLimitedAdminAuthenticationForm


@admin.register(Champion)
class ChampionAdmin(admin.ModelAdmin):
    list_display = ('name', 'hero_id', 'role', 'winrate', 'pickrate', 'banrate', 'matches', 'synced_at')
    list_filter = ('role',)
    search_fields = ('name', 'title')


@admin.register(Build)
class BuildAdmin(admin.ModelAdmin):
    list_display = ('title', 'champion', 'creator_name', 'favorites', 'api_build_id', 'created_at')
    list_filter = ('champion__role',)
    search_fields = ('title', 'champion__name', 'creator_name')


@admin.register(BuildRating)
class BuildRatingAdmin(admin.ModelAdmin):
    list_display = ('build', 'user', 'score', 'updated_at')
    list_filter = ('score',)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('author', 'build', 'summoner', 'created_at', 'updated_at')
    search_fields = ('author__username', 'content')
    list_filter = ('created_at',)


class ForumReplyInline(admin.TabularInline):
    model = ForumReply
    extra = 0


@admin.register(ForumPost)
class ForumPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'champion', 'created_at')
    search_fields = ('title', 'content', 'author__username')
    list_filter = ('champion__role', 'created_at')
    inlines = [ForumReplyInline]


@admin.register(ForumReply)
class ForumReplyAdmin(admin.ModelAdmin):
    list_display = ('post', 'author', 'created_at')
    search_fields = ('content', 'author__username')


@admin.register(Reaction)
class ReactionAdmin(admin.ModelAdmin):
    list_display = ('user', 'kind', 'content_type', 'object_id', 'created_at')
    list_filter = ('kind', 'content_type')


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'slot_type', 'tier', 'cost', 'is_active_item')
    list_filter = ('slot_type', 'tier')
    search_fields = ('name',)


@admin.register(Summoner)
class SummonerAdmin(admin.ModelAdmin):
    list_display = ('name', 'tagline', 'leaderboard_rank', 'tier', 'wins', 'losses', 'main_champion')
    search_fields = ('name',)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'summoner_name')
    search_fields = ('user__username', 'user__email')


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'username', 'ip_address', 'successful', 'is_locked')
    list_filter = ('successful', 'created_at')
    search_fields = ('username', 'ip_address')
    readonly_fields = ('username', 'ip_address', 'successful', 'created_at')
    actions = ['unlock_selected']

    def has_add_permission(self, request):
        return False

    @admin.display(boolean=True, description="Zablokowany teraz")
    def is_locked(self, obj):
        return lock_status(obj.username, obj.ip_address)[0]

    @admin.action(description="Odblokuj wybrane loginy i adresy IP")
    def unlock_selected(self, request, queryset):
        removed = 0
        for username, ip in set(queryset.values_list('username', 'ip_address')):
            removed += unlock(username=username) + unlock(ip=ip)
        self.message_user(request, f"Odblokowano. Usunięto {removed} nieudanych prób.")


@admin.register(AuthEvent)
class AuthEventAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'kind', 'username', 'ip_address', 'user_agent')
    list_filter = ('kind', 'created_at')
    search_fields = ('username', 'ip_address')
    readonly_fields = ('user', 'username', 'kind', 'ip_address', 'user_agent', 'created_at')

    def has_add_permission(self, request):
        return False


@admin.register(UserSession)
class UserSessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'ip_address', 'created_at', 'last_seen', 'ended_at')
    list_filter = ('ended_at',)
    search_fields = ('user__username', 'ip_address')
    readonly_fields = ('user', 'session_key', 'ip_address', 'user_agent', 'created_at', 'last_seen', 'ended_at')

    def has_add_permission(self, request):
        return False
