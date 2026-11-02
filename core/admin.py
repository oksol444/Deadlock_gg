# core/admin.py
from django.contrib import admin
from .models import UserProfile, Champion, Item, Build, Summoner, Comment, ForumPost


@admin.register(Champion)
class ChampionAdmin(admin.ModelAdmin):
    list_display = ('name', 'role', 'winrate', 'pickrate', 'banrate')
    list_filter = ('role',)
    search_fields = ('name', 'title')


@admin.register(Build)
class BuildAdmin(admin.ModelAdmin):
    list_display = ('title', 'champion', 'creator_name', 'winrate', 'created_at')
    list_filter = ('champion__role',)
    search_fields = ('title', 'champion__name', 'creator_name')


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('author', 'build', 'summoner', 'created_at', 'updated_at')
    search_fields = ('author__username', 'content')
    list_filter = ('created_at',)


@admin.register(ForumPost)
class ForumPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'champion', 'created_at')
    search_fields = ('title', 'content', 'author__username')
    list_filter = ('champion__role', 'created_at')


admin.site.register(UserProfile)
admin.site.register(Item)
admin.site.register(Summoner)