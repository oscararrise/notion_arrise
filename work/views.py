from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render,redirect,get_object_or_404
from django.db.models import Q,Sum
from django.views.decorators.http import require_POST
from django.http import HttpResponseBadRequest
from django.utils import timezone
from .models import Project,Task,Note,Status
from .forms import ProjectForm,TaskForm,NoteForm
@login_required
def dashboard(request):
    p=Project.objects.exclude(status__in=[Status.ARCHIVED,Status.CANCELLED])
    t=Task.objects.exclude(status__in=[Status.ARCHIVED,Status.CANCELLED])
    return render(request,"work/dashboard.html",{"active":p.filter(status=Status.ACTIVE).count(),"pending":t.exclude(status=Status.DONE).count(),"blocked":t.filter(status=Status.BLOCKED).count(),"roi":p.aggregate(total=Sum("monthly_roi"))["total"] or 0,"recent":p.prefetch_related("leads")[:5],"mine":t.filter(assignee=request.user).exclude(status=Status.DONE)[:6],"overdue":t.exclude(status=Status.DONE).filter(due_date__lt=timezone.localdate()).count()})
def groups(query):
    return [(label,query.filter(status=value),value) for value,label in Status.choices]
@login_required
def projects(request):
    q=request.GET.get("q","").strip()
    data=Project.objects.prefetch_related("leads")
    if q: data=data.filter(Q(title__icontains=q)|Q(impact_area__icontains=q)|Q(description__icontains=q))
    if request.GET.get("status") in Status.values: data=data.filter(status=request.GET["status"])
    return render(request,"work/projects.html",{"groups":groups(data),"q":q,"statuses":Status.choices,"count":data.count()})
def task_list(request,only_backlog=False):
    data=Task.objects.select_related("project","assignee")
    if only_backlog: data=data.filter(status=Status.BACKLOG)
    q=request.GET.get("q","").strip()
    if q: data=data.filter(Q(title__icontains=q)|Q(description__icontains=q)|Q(project__title__icontains=q))
    if request.GET.get("mine")=="1": data=data.filter(assignee=request.user)
    if request.GET.get("priority") in Task.Priority.values: data=data.filter(priority=request.GET["priority"])
    return render(request,"work/tasks.html",{"groups":groups(data),"items":data,"q":q,"priorities":Task.Priority.choices,"statuses":Status.choices,"backlog":only_backlog,"board":request.GET.get("view")=="board" and not only_backlog})
@login_required
def tasks(request): return task_list(request)
@login_required
def backlog(request): return task_list(request,True)
def edit(request,model,form_class,pk,destination,title):
    obj=get_object_or_404(model,pk=pk) if pk else None
    form=form_class(request.POST if request.method=="POST" else None,instance=obj)
    if request.method=="POST" and form.is_valid():
        instance=form.save(commit=False)
        if isinstance(instance,Note) and not obj: instance.author=request.user
        instance.save()
        form.save_m2m()
        messages.success(request,"Saved successfully.")
        return redirect(destination)
    return render(request,"work/edit.html",{"form":form,"heading":title,"obj":obj,"destination":destination})
@login_required
def project_edit(request,pk=None): return edit(request,Project,ProjectForm,pk,"projects","Edit project" if pk else "New project")
@login_required
def task_edit(request,pk=None): return edit(request,Task,TaskForm,pk,"tasks","Edit task" if pk else "New task")
@login_required
def note_edit(request,pk=None): return edit(request,Note,NoteForm,pk,"ops","Edit note" if pk else "New note")
@login_required
@require_POST
def move_task(request,pk):
    task=get_object_or_404(Task,pk=pk)
    status=request.POST.get("status")
    if status not in Status.values: return HttpResponseBadRequest("Invalid status")
    task.status=status
    task.save(update_fields=["status","updated_at"])
    return redirect("tasks")
@login_required
def ops(request): return render(request,"work/ops.html",{"notes":Note.objects.select_related("author")})
