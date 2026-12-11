from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from work import views
urlpatterns=[
 path("admin/",admin.site.urls),path("login/",auth.LoginView.as_view(template_name="work/login.html"),name="login"),
 path("logout/",auth.LogoutView.as_view(),name="logout"),
 path("",views.dashboard,name="dashboard"),path("projects/",views.projects,name="projects"),
 path("tasks/",views.tasks,name="tasks"),path("backlog/",views.backlog,name="backlog"),
 path("projects/bulk/",views.project_bulk,name="project_bulk"),path("projects/quick/",views.project_quick,name="project_quick"),path("projects/<int:pk>/inline/",views.project_inline,name="project_inline"),
 path("projects/new/",views.project_edit,name="project_new"),path("projects/<int:pk>/",views.project_edit,name="project_edit"),
 path("tasks/new/",views.task_edit,name="task_new"),path("tasks/<int:pk>/",views.task_edit,name="task_edit"),
 path("tasks/<int:pk>/move/",views.move_task,name="move_task"),path("ops/",views.ops,name="ops"),
 path("ops/new/",views.note_edit,name="note_new"),path("ops/<int:pk>/",views.note_edit,name="note_edit"),
]
