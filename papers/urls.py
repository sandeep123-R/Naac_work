from django.urls import path
from . import views
from django.conf.urls.static import static
from django.conf import settings
urlpatterns = [
    path('', views.login_view, name='login'),
    
    # The new Landing Menu
    path('menu/', views.landing_view, name='landing'),
    
    # Option 1: The Form
    path('create/', views.create_paper_view, name='create_paper'),
    
    # Option 2: The Dashboard
    path('dashboard/', views.dashboard_view, name='dashboard'),
    
    path('logout/', views.logout_view, name='logout'),
    path('view-paper/<str:paper_id>/', views.view_paper, name='view_paper'),
    path('edit/<str:paper_id>/', views.edit_paper_view, name='edit_paper'),
    path('create-mid-paper/', views.generate_mid_paper, name='generate_mid_paper'),
    path('profile/', views.profile_view, name='profile'),
    path('hod-dashboard/', views.hod_dashboard, name='hod_dashboard'),
    path('hod-login/', views.hod_login_view, name='hod_login'),
    path('upload-pdf/', views.upload_pdf_view, name='upload_pdf'),
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('create-bba-paper/', views.create_bba_paper, name='create_bba_paper'),
    path('generate-bba-paper/', views.generate_bba_paper, name='generate_bba_paper'),
    path('edit-bba-paper/<str:paper_id>/', views.edit_bba_paper, name='edit_bba_paper'),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)