# core/urls.py
from django.urls import path
from django.contrib.auth import views as auth_views
from . import views
from .login_limit import RateLimitedAuthenticationForm

urlpatterns = [
    path('', views.index, name='index'),
    path('champion/<int:pk>/', views.champion_detail, name='champion_detail'),
    path('build/<int:pk>/', views.build_detail, name='build_detail'),
    path('build/<int:pk>/rate/', views.rate_build, name='rate_build'),
    path('summoner/<int:pk>/', views.summoner_detail, name='summoner_detail'),
    path('forum/', views.forum_list, name='forum_list'),
    path('forum/<int:pk>/', views.forum_detail, name='forum_detail'),
    path('forum/<int:pk>/edit/', views.edit_forum_post, name='edit_forum_post'),
    path('forum/<int:pk>/delete/', views.delete_forum_post, name='delete_forum_post'),
    path('forum/reply/<int:pk>/edit/', views.edit_forum_reply, name='edit_forum_reply'),
    path('forum/reply/<int:pk>/delete/', views.delete_forum_reply, name='delete_forum_reply'),
    path('comment/<int:pk>/edit/', views.edit_comment, name='edit_comment'),
    path('comment/<int:pk>/delete/', views.delete_comment, name='delete_comment'),
    path('react/<str:target>/<int:pk>/<str:kind>/', views.toggle_reaction, name='toggle_reaction'),
    path('register/', views.register_view, name='register'),
    path('register/sent/', views.activation_sent, name='activation_sent'),
    path('register/resend/', views.resend_activation, name='resend_activation'),
    path('activate/<str:uidb64>/<str:token>/', views.activate_account, name='activate'),
    path('login/', auth_views.LoginView.as_view(
        template_name='core/login.html', authentication_form=RateLimitedAuthenticationForm), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
]
