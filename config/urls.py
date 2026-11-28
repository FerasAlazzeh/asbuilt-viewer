from django.contrib import admin
from django.urls import path, include
# from django.conf import settings
# from django.conf.urls.static import static
from asbuilt.views import AsbuiltSearch, AsbuiltViewer
from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import RedirectView

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='asbuilt-viewer'), name='home'),
    path('admin/', admin.site.urls, name='admin'),
    path('login/', LoginView.as_view(template_name='login.html'), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('api/', include('main.urls'), name='api'),
    path('asbuilt-viewer/', AsbuiltViewer.as_view(), name='asbuilt-viewer'),
    path('asbuilt-search/', AsbuiltSearch.as_view(), name='asbuilt-search'),
]


#  for running locally, in production this throttles the application, let apache search static content
# urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)