from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import render,redirect,get_object_or_404
from django.db.models import Q,Sum
from django.db import transaction
from django.contrib.auth import get_user_model
from django import forms
from django.http import JsonResponse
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
    view=request.GET.get("view","all")
    if view=="active": data=data.exclude(status__in=[Status.DONE,Status.ARCHIVED,Status.CANCELLED])
    if view=="mine": data=data.filter(leads=request.user)
    sort=request.GET.get("sort","updated")
    data=data.order_by({"title":"title","due":"due_date","progress":"-progress","roi":"-monthly_roi"}.get(sort,"-updated_at"),"pk")
    return render(request,"work/projects.html",{"groups":sorted(groups(data),key=lambda group: ["active","planned","backlog","blocked","done","archived","cancelled"].index(group[2])),"q":q,"statuses":Status.choices,"count":data.count(),"view":view,"sort":sort,"people":get_user_model().objects.order_by("first_name","username")})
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


@login_required
@require_POST
@transaction.atomic
def project_inline(request,pk):
    project=get_object_or_404(Project.objects.select_for_update(),pk=pk)
    field=request.POST.get("field")
    allowed={"title","status","progress","start_date","due_date","completed_date","decommission_date","project_type","impact_area","stakeholders","monthly_roi","units_per_month","minutes_per_run","monthly_hours_saved","leads"}
    if field not in allowed: return JsonResponse({"error":"Unsupported field"},status=400)
    InlineForm=forms.modelform_factory(Project,fields=[field])
    form=InlineForm(request.POST,instance=project)
    if not form.is_valid(): return JsonResponse({"error": "; ".join(message for errors in form.errors.values() for message in errors)},status=400)
    form.save()
    return JsonResponse({"ok":True,"annual_roi":str(project.annual_roi) if project.annual_roi is not None else ""})

@login_required
@require_POST
def project_bulk(request):
    ids=request.POST.getlist("ids")
    status=request.POST.get("status")
    if status not in Status.values or not ids or not all(i.isdigit() for i in ids):
        return HttpResponseBadRequest("Invalid selection")
    count=Project.objects.filter(pk__in=ids).update(status=status,updated_at=timezone.now())
    messages.success(request,f"{count} projects updated.")
    return redirect("projects")

@login_required
@require_POST
def project_quick(request):
    title=request.POST.get("title","").strip()
    status=request.POST.get("status")
    if not title or len(title)>220 or status not in Status.values: return HttpResponseBadRequest("Invalid project")
    Project.objects.create(title=title,status=status)
    return redirect("projects")
