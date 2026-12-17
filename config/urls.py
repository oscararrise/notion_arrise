from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path
from work import views, workspace
urlpatterns=[
 path("workspace/export/",workspace.export_excel,name="workspace_export"),path("workspace/data/",workspace.data,name="workspace_data"),path("workspace/mutate/",workspace.mutate,name="workspace_mutate"),
 path("projects/<int:pk>/page/",workspace.detail,name="project_page"),path("projects/<int:pk>/page/action/",workspace.page_action,name="page_action"),path("projects/<int:pk>/attachments/",workspace.page_attachments,name="page_attachments"),path("attachments/<int:pk>/preview/",workspace.image_preview,name="attachment_preview"),path("attachments/<int:pk>/download/",workspace.download,name="attachment_download"),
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
