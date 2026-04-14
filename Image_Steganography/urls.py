from django.contrib import admin
from django.urls import path
from MainApp import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),

    path('register/', views.register, name='register'),
    path('RegisterAction/', views.RegisterAction, name='RegisterAction'),

    path('', views.index, name='index'),
    path('LogAction/', views.LogAction, name='LogAction'),
    path('home/', views.home, name='home'),

    path('encode/', views.encode, name='encode'),
    path('EncodeAction/', views.EncodeAction, name='EncodeAction'),

    path('decode/', views.decode, name='decode'),
    path('DecodeAction/', views.DecodeAction, name='DecodeAction'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL,
                          document_root=settings.MEDIA_ROOT)