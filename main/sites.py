from django.conf import settings
from django.contrib.admin.apps import AdminConfig
from django.shortcuts import redirect
from unfold.sites import UnfoldAdminSite


class ArchiveAdminSite(UnfoldAdminSite):
    """The admin, styled by django-unfold (sidebar, colours and logo are in settings.UNFOLD)."""
    site_header = settings.SITE_NAME + ' Admin'
    site_title = settings.SITE_NAME + ' Admin'
    site_url = '/asbuilt-viewer/'  # the admin's "View site" link

    def index(self, request, extra_context=None):
        # the sidebar already lists everything, so the admin opens on the documents list
        return redirect('admin:main_document_changelist')


class ArchiveAdminConfig(AdminConfig):
    """Use ArchiveAdminSite as the admin site (replaces 'django.contrib.admin' in INSTALLED_APPS)."""
    default_site = 'main.sites.ArchiveAdminSite'
