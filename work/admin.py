from django.contrib import admin
from .models import Project,Task,Note
admin.site.register([Project,Task,Note])
