from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    # Point everything to the 'papers' app
    path('', include('papers.urls')), 
]