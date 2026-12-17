"""Authenticated workspace API. Existing project fields remain the source of truth."""
import ast, csv, io, json, math, re
from datetime import date
from decimal import Decimal
from pathlib import Path
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction, IntegrityError
from django.http import JsonResponse, HttpResponse, FileResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.clickjacking import xframe_options_sameorigin
from .models import (Project, Task, Status, SavedView, UserViewPreference, PropertyDefinition,
    PropertyValue, PageBlock, Comment, ActivityLog, Attachment, Notification, AutomationRule)

FIELDS = [
    ("title","Project","text"),("leads","Lead","person"),("status","Status","status"),
    ("start_date","Start date","date"),("due_date","Estimated completed date","date"),
    ("progress","Progress","number"),("project_type","Project type","select"),
    ("completed_date","Final completed date","date"),("impact_area","Impact area","multi"),
    ("stakeholders","Stakeholders","text"),("monthly_roi","Monthly ROI","money"),
    ("annual_roi","12 month ROI estimate","money"),("description","Description","text"),
    ("decommission_date","Decommission date","date"),("units_per_month","Units / month","number"),
    ("minutes_per_run","Minutes / run","number"),("monthly_hours_saved","Monthly hours saved","number"),
]
EDITABLE = {f[0] for f in FIELDS} - {"annual_roi"}
BLOCK_TYPES={"paragraph","heading","todo","bullet","toggle","code","table","image","file","callout","divider"}
def error(message, status=400):
    return JsonResponse({"error":str(message)},status=status)
def body(request):
    if len(request.body)>1_000_000: raise ValueError("Request too large")
    data=json.loads(request.body or "{}")
    if not isinstance(data,dict): raise ValueError("Expected an object")
    return data
def json_value(value):
    if isinstance(value,(Decimal,date)): return str(value)
    return value
def snapshot(p, field):
    if field=="leads": return sorted(u.pk for u in p.leads.all())
    if field=="impact_area": return [s.strip() for s in p.impact_area.split(",") if s.strip()]
    return json_value(getattr(p,field))
def log(p,user,field,before,after):
    if before!=after: ActivityLog.objects.create(project=p,actor=user,field=field,before=before,after=after)
def notify_mentions(project,user,text):
    names=set(re.findall(r"(?<!\w)@([\w.-]+)",text))
    for person in get_user_model().objects.filter(username__in=names,is_active=True).exclude(pk=user.pk):
        Notification.objects.create(recipient=person,project=project,message=f"{user.username} mentioned you in {project.title}"[:250])
def run_rules(p,user,old):
    if old==p.status: return
    for rule in AutomationRule.objects.filter(enabled=True,trigger_status=p.status):
        if rule.action=="progress":
            prior=p.progress;p.progress=rule.progress;p.save(update_fields=["progress","updated_at"])
            log(p,user,"progress",prior,p.progress)
        elif rule.action=="notify":
            Notification.objects.bulk_create([Notification(recipient=u,project=p,message=f"{p.title}: {p.get_status_display()}"[:250]) for u in p.leads.filter(is_active=True)])
def formula(expression, values):
    """Only arithmetic on known numeric properties; no eval, attributes or calls."""
    if len(expression)>250: raise ValueError("Formula too long")
    operators={ast.Add:lambda a,b:a+b,ast.Sub:lambda a,b:a-b,ast.Mult:lambda a,b:a*b,ast.Div:lambda a,b:a/b}
    def visit(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float): return Decimal(str(n.value))
        if isinstance(n,ast.Name) and n.id in values: return Decimal(str(values[n.id] or 0))
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)): return visit(n.operand)*(-1 if isinstance(n.op,ast.USub) else 1)
        if isinstance(n,ast.BinOp) and type(n.op) in operators: return operators[type(n.op)](visit(n.left),visit(n.right))
        raise ValueError("Use numeric field names and + - * / only")
    result=visit(ast.parse(expression,mode="eval").body)
    if not result.is_finite() or abs(result)>Decimal("1e20"): raise ValueError("Formula result out of range")
    return str(result.quantize(Decimal(".01")))
def project_json(p,props):
    values={key:snapshot(p,key) for key,_,_ in FIELDS}
    custom={str(v.property_id):v.value for v in p.custom_values.all()}
    numeric={key:values[key] for key,_,kind in FIELDS if kind in ("number","money")}
    for prop in props:
        k=f"p_{prop.pk}"
        if prop.kind=="number": numeric[k]=custom.get(str(prop.pk))
        values[k]=custom.get(str(prop.pk))
    for prop in props:
        if prop.kind=="formula":
            try: values[f"p_{prop.pk}"]=formula(prop.formula,numeric)
            except (ValueError,ArithmeticError,SyntaxError): values[f"p_{prop.pk}"]=None
    return {"id":p.pk,"revision":p.revision,"position":p.board_position,**values}
def view_json(v,user):
    return {"id":v.pk,"name":v.name,"shared":v.shared,"owner":v.owner_id==user.pk,"config":v.config}
def accessible_views(user):
    from django.db.models import Q
    return SavedView.objects.filter(Q(owner=user)|Q(shared=True)).order_by("name","pk")
@login_required
@require_GET
def data(request):
    props=list(PropertyDefinition.objects.filter(archived=False).order_by("pk"))
    try: offset=max(0,int(request.GET.get("offset",0)))
    except ValueError: return error("Invalid offset")
    qs=Project.objects.prefetch_related("leads","custom_values").order_by("pk")
    rows=list(qs[offset:offset+251])
    people=list(get_user_model().objects.order_by("first_name","username").values("id","username","first_name","last_name","is_active"))
    return JsonResponse({"rows":[project_json(p,props) for p in rows[:250]],"next":offset+250 if len(rows)>250 else None,
        "fields":[{"key":k,"name":n,"kind":t} for k,n,t in FIELDS]+[{"key":f"p_{p.pk}","id":p.pk,"name":p.name,"kind":p.kind,"options":p.options,"formula":p.formula} for p in props],
        "people":people,"statuses":list(Status.choices),"views":[view_json(v,request.user) for v in accessible_views(request.user)],
        "prefs":{v.key:v.config for v in UserViewPreference.objects.filter(user=request.user)},
        "notifications":list(Notification.objects.filter(recipient=request.user,read=False).order_by("-created_at")[:30].values("id","message","project_id")),
        "rules":list(AutomationRule.objects.values("id","name","trigger_status","action","progress","enabled"))})
def validate_custom(prop,value,project):
    if value is None or value=="": return None
    kind=prop.kind
    if kind=="formula": raise ValueError("Formula is read-only")
    if kind=="number":
        d=Decimal(str(value))
        if not d.is_finite() or abs(d)>Decimal("1e15"): raise ValueError("Invalid number")
        return str(d)
    if kind=="date": return date.fromisoformat(value).isoformat()
    if kind=="checkbox":
        if type(value)!=bool: raise ValueError("Expected boolean")
        return value
    if kind=="multi":
        if not isinstance(value,list) or any(v not in prop.options for v in value): raise ValueError("Invalid options")
        return list(dict.fromkeys(value))
    if kind in ("select","status") and value not in prop.options: raise ValueError("Invalid option")
    if kind=="person":
        if not isinstance(value,list) or any(type(v)!=int for v in value): raise ValueError("Invalid people")
        if get_user_model().objects.filter(pk__in=value).count()!=len(set(value)): raise ValueError("Unknown person")
        return list(dict.fromkeys(value))
    if kind=="relation":
        if type(value)!=int or not Project.objects.filter(pk=value).exists(): raise ValueError("Unknown project")
        return value
    if kind=="file":
        if type(value)!=int or not project.attachments.filter(pk=value).exists(): raise ValueError("Choose an attachment in this project")
        return value
    if not isinstance(value,str) or len(value)>10000: raise ValueError("Invalid text")
    if kind=="url": URLValidator(schemes=["http","https"])(value)
    return value
def set_field(p,user,key,value):
    if not isinstance(key,str): raise ValueError("Invalid field")
    if key.startswith("p_"):
        prop=get_object_or_404(PropertyDefinition,pk=key[2:],archived=False)
        value=validate_custom(prop,value,p)
        obj=PropertyValue.objects.filter(project=p,property=prop).first()
        prior=obj.value if obj else None
        PropertyValue.objects.update_or_create(project=p,property=prop,defaults={"value":value})
        log(p,user,key,prior,value)
        return
    if key not in EDITABLE: raise ValueError("Unsupported property")
    before=snapshot(p,key)
    if key=="impact_area" and isinstance(value,list): value=", ".join(value)
    form=forms.modelform_factory(Project,fields=[key])({key:value if value is not None else ""},instance=p)
    if not form.is_valid(): raise ValueError("; ".join(m for errors in form.errors.values() for m in errors))
    old=p.status if key!="status" else before
    form.save()
    log(p,user,key,before,snapshot(p,key))
    if key=="status": run_rules(p,user,old)
def locked(pk): return get_object_or_404(Project.objects.select_for_update(),pk=pk)
def bump(p):
    p.revision+=1;p.save(update_fields=["revision","updated_at"])
def cfg(value):
    if not isinstance(value,dict) or len(json.dumps(value))>25000: raise ValueError("Invalid configuration")
    # UI preferences are inert JSON and never interpreted as executable code.
    return value
@login_required
@require_POST
def mutate(request):
    try:
        d=body(request); action=d.get("action")
        with transaction.atomic():
            if action=="edit":
                p=locked(d["id"])
                if d.get("revision")!=p.revision: return error("Project changed. Reload before editing.",409)
                set_field(p,request.user,d["field"],d.get("value"));bump(p)
                return JsonResponse({"row":project_json(Project.objects.prefetch_related("leads","custom_values").get(pk=p.pk),list(PropertyDefinition.objects.filter(archived=False)))})
            if action=="bulk":
                ids=d["ids"]
                if not isinstance(ids,list) or not ids or len(ids)>1000: raise ValueError("Invalid selection")
                for p in Project.objects.select_for_update().filter(pk__in=ids).order_by("pk"):
                    set_field(p,request.user,d["field"],d.get("value"));bump(p)
            elif action=="paste":
                edits=d["edits"]
                if not isinstance(edits,list) or not edits or len(edits)>500: raise ValueError("Paste up to 500 cells")
                projects={p.pk:p for p in Project.objects.select_for_update().filter(pk__in={e["id"] for e in edits}).order_by("pk")}
                for e in edits:
                    p=projects[e["id"]]
                    if p.revision!=e["revision"]: raise ValueError("Project changed; reload before pasting")
                    set_field(p,request.user,e["field"],e.get("value"))
                for p in projects.values(): bump(p)
            elif action=="new":
                title=str(d.get("title","")).strip();state=d.get("status",Status.PLANNED)
                if not title or len(title)>220 or state not in Status.values: raise ValueError("Invalid project")
                p=Project.objects.create(title=title,status=state)
                if d.get("mine"): p.leads.add(request.user)
                log(p,request.user,"created",None,title)
                return JsonResponse({"id":p.pk})
            elif action=="duplicate":
                p=locked(d["id"]); leads=list(p.leads.all()); values=list(p.custom_values.all()); p.pk=None;p.title=(p.title+" (copy)")[:220];p.revision=0;p.save();p.leads.set(leads)
                PropertyValue.objects.bulk_create([PropertyValue(project=p,property=v.property,value=v.value) for v in values if v.property.kind!="file"])
                log(p,request.user,"created",None,p.title)
            elif action=="move":
                p=locked(d["id"])
                if d.get("revision")!=p.revision: return error("Project changed. Reload before moving.",409)
                target=d["status"]; ids=d.get("order",[])
                if target not in Status.values or not isinstance(ids,list) or len(ids)>2000 or any(type(i)!=int for i in ids): raise ValueError("Invalid lane")
                set_field(p,request.user,"status",target);bump(p)
                for pos,pk in enumerate(ids):
                    Project.objects.filter(pk=pk,status=target).update(board_position=pos+1)
            elif action=="pref":
                key=str(d["key"])[:80]
                UserViewPreference.objects.update_or_create(user=request.user,key=key,defaults={"config":cfg(d["config"])})
            elif action=="view_save":
                name=str(d["name"]).strip()
                if not name or len(name)>100: raise ValueError("Invalid view name")
                vals={"name":name,"shared":bool(d.get("shared")),"config":cfg(d["config"])}
                if d.get("id"): v=get_object_or_404(SavedView,pk=d["id"],owner=request.user); [setattr(v,k,x) for k,x in vals.items()];v.save()
                else: v=SavedView.objects.create(owner=request.user,**vals)
                return JsonResponse({"view":view_json(v,request.user)})
            elif action=="view_delete": get_object_or_404(SavedView,pk=d["id"],owner=request.user).delete()
            elif action=="property":
                name=str(d["name"]).strip();kind=d["kind"];opts=d.get("options",[]);expr=str(d.get("formula",""))
                if not name or len(name)>100 or kind not in PropertyDefinition.Kind.values or not isinstance(opts,list) or len(opts)>100 or any(not isinstance(x,str) or not x.strip() or len(x)>100 for x in opts): raise ValueError("Invalid property")
                if kind=="formula":
                    vals={k:1 for k,_,t in FIELDS if t in ("number","money")}
                    vals.update({f"p_{pk}":1 for pk in PropertyDefinition.objects.filter(kind="number",archived=False).values_list("pk",flat=True)})
                    formula(expr,vals)
                PropertyDefinition.objects.create(name=name,kind=kind,options=list(dict.fromkeys(opts)),formula=expr)
            elif action=="property_archive": PropertyDefinition.objects.filter(pk=d["id"]).update(archived=True)
            elif action=="rule":
                r=AutomationRule(name=str(d["name"]),trigger_status=d["status"],action=d["rule_action"],progress=d.get("progress",100))
                r.full_clean();r.save()
            elif action=="rule_toggle": AutomationRule.objects.filter(pk=d["id"]).update(enabled=bool(d["enabled"]))
            elif action=="read": Notification.objects.filter(recipient=request.user,pk=d["id"]).update(read=True)
            else: raise ValueError("Unknown action")
        return JsonResponse({"ok":True})
    except (ValueError,TypeError,KeyError,ValidationError,IntegrityError,ArithmeticError,SyntaxError) as exc: return error(exc)

@login_required
@xframe_options_sameorigin
def detail(request,pk):
    p=get_object_or_404(Project,pk=pk)
    blocks=list(p.blocks.all())
    for b in blocks:
        if b.kind=="table": b.cells=[line.split("\t") for line in b.text.splitlines()]
        if b.kind in ("file","image") and b.text.strip().isdigit(): b.attachment=p.attachments.filter(pk=int(b.text.strip())).defer("content").first()
    return render(request,"work/project_page.html",{"project":p,"blocks":blocks,"comments":p.comments.select_related("author").order_by("-created_at"),"activity":p.activity.select_related("actor")[:100],"attachments":p.attachments.defer("content"),"tasks":p.tasks.select_related("assignee"),"block_types":sorted(BLOCK_TYPES)})
@login_required
@require_POST
def page_action(request,pk):
    try:
        with transaction.atomic():
            p=locked(pk);action=request.POST.get("action"); user=request.user
            if action=="comment":
                text=request.POST.get("body","").strip()
                if not text or len(text)>10000: raise ValueError("Invalid comment")
                Comment.objects.create(project=p,author=user,body=text);notify_mentions(p,user,text)
            elif action=="block":
                kind=request.POST.get("kind"); text=request.POST.get("text","")
                if kind not in BLOCK_TYPES or len(text)>50000: raise ValueError("Invalid block")
                if request.POST.get("id"):
                    b=get_object_or_404(PageBlock,pk=request.POST["id"],project=p);before=b.text;b.kind=kind;b.text=text;b.checked=request.POST.get("checked")=="on";b.save();log(p,user,f"block:{b.pk}",before,text)
                else:
                    b=PageBlock.objects.create(project=p,kind=kind,text=text,position=p.blocks.count(),checked=request.POST.get("checked")=="on");log(p,user,f"block:{b.pk}",None,text)
            elif action=="block_delete":
                b=get_object_or_404(PageBlock,pk=request.POST["id"],project=p);log(p,user,f"block:{b.pk}",b.text,None);b.delete()
            elif action=="block_move":
                blocks=list(p.blocks.all());b=get_object_or_404(PageBlock,pk=request.POST["id"],project=p);i=blocks.index(b);j=i+(-1 if request.POST.get("direction")=="up" else 1)
                if 0<=j<len(blocks):
                    blocks[i],blocks[j]=blocks[j],blocks[i]
                    for i,b in enumerate(blocks): b.position=i
                    PageBlock.objects.bulk_update(blocks,["position"])
            elif action=="upload":
                f=request.FILES.get("file")
                if not f or f.size>1_500_000: raise ValueError("Choose a file up to 1.5 MB")
                Attachment.objects.create(project=p,author=user,name=Path(f.name).name[:255],content=f.read())
            elif action=="restore":
                a=get_object_or_404(ActivityLog,pk=request.POST["id"],project=p)
                if a.field not in EDITABLE and not a.field.startswith("p_"): raise ValueError("This event cannot be restored")
                set_field(p,user,a.field,a.before);bump(p)
            else: raise ValueError("Unknown action")
        from django.shortcuts import redirect
        return redirect("project_page",pk=pk)
    except (ValueError,TypeError,KeyError,ValidationError,IntegrityError,ArithmeticError) as exc: return error(exc)
@login_required
@require_GET
def download(request,pk):
    a=get_object_or_404(Attachment,pk=pk)
    response=FileResponse(io.BytesIO(a.content),as_attachment=True,filename=a.name,content_type="application/octet-stream")
    response["X-Content-Type-Options"]="nosniff"
    return response
@login_required
@require_GET
def page_attachments(request,pk):
    p=get_object_or_404(Project,pk=pk)
    return JsonResponse({"attachments":list(p.attachments.values("id","name"))})

@login_required
@require_POST
def export_excel(request):
    """Export the current client-filtered selection as real XLSX; server re-reads records."""
    from openpyxl import Workbook
    try:
        d=body(request); ids=d["ids"]; columns=d["columns"]
        if not isinstance(ids,list) or len(ids)>20000 or not isinstance(columns,list): raise ValueError("Invalid export")
        props=list(PropertyDefinition.objects.filter(archived=False))
        labels={k:n for k,n,_ in FIELDS}|{f"p_{p.pk}":p.name for p in props}
        columns=[k for k in columns if k in labels]
        if not columns: raise ValueError("Select columns")
        records={p.pk:p for p in Project.objects.filter(pk__in=ids).prefetch_related("leads","custom_values")}
        names={u.pk:u.get_full_name() or u.username for u in get_user_model().objects.all()}
        people_keys={"leads"}|{f"p_{p.pk}" for p in props if p.kind=="person"}
        wb=Workbook(write_only=True);sheet=wb.create_sheet("Projects")
        def safe_cell(v):
            if isinstance(v,list): v=", ".join(str(x) for x in v)
            if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")): v="'"+v
            return v
        sheet.append([safe_cell(labels[k]) for k in columns])
        for pk in ids:
            if pk not in records: continue
            row=project_json(records[pk],props)
            sheet.append([safe_cell([names.get(x,str(x)) for x in row[k]]) if k in people_keys and isinstance(row[k],list) else safe_cell(Status(row[k]).label) if k=="status" else safe_cell(row[k]) for k in columns])
        stream=io.BytesIO();wb.save(stream);stream.seek(0)
        return FileResponse(stream,as_attachment=True,filename="projects.xlsx",content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except (TypeError,KeyError,ValueError) as exc: return error(exc)

@login_required
@require_GET
def image_preview(request,pk):
    a=get_object_or_404(Attachment,pk=pk)
    content=bytes(a.content)
    if content.startswith(b"\x89PNG\r\n\x1a\n"): kind="image/png"
    elif content.startswith(b"\xff\xd8\xff"): kind="image/jpeg"
    elif content.startswith((b"GIF87a",b"GIF89a")): kind="image/gif"
    else: return error("Unsupported image",415)
    result=HttpResponse(content,content_type=kind)
    result["X-Content-Type-Options"]="nosniff"
    result["Content-Security-Policy"]="default-src 'none'; sandbox"
    return result
