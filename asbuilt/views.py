from django.views.generic import TemplateView
from django.contrib.auth.mixins import LoginRequiredMixin


class AsbuiltViewer(LoginRequiredMixin, TemplateView):
    template_name = 'AsbuiltViewer.html'


class AsbuiltSearch(LoginRequiredMixin, TemplateView):
    template_name = 'AsbuiltSearch.html'

