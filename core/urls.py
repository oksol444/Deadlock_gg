# core/urls.py
from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('champion/<int:pk>/', views.champion_detail, name='champion_detail'),
    path('summoner/<int:pk>/', views.summoner_detail, name='summoner_detail'),
    path('forum/', views.forum_list, name='forum_list'),
    path('forum/<int:pk>/edit/', views.edit_forum_post, name='edit_forum_post'),
    path('forum/<int:pk>/delete/', views.delete_forum_post, name='delete_forum_post'),
    path('comment/<int:pk>/edit/', views.edit_comment, name='edit_comment'),
    path('comment/<int:pk>/delete/', views.delete_comment, name='delete_comment'),
    path('register/', views.register_view, name='register'),
    path('login/', auth_views.LoginView.as_view(template_name='core/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
]