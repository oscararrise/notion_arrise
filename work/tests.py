from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from .models import Project,Task,Status,Note
from .forms import ProjectForm
@override_settings(ALLOWED_HOSTS=["testserver"])
class WorkspaceTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(username="tester",password="test-password")
    def test_auth_required(self):
        for name in ["dashboard","projects","tasks","backlog","ops"]:
            self.assertEqual(self.client.get(reverse(name), secure=True).status_code,302)
    def test_pages(self):
        self.client.force_login(self.user)
        for name in ["dashboard","projects","tasks","backlog","ops","project_new","task_new","note_new"]:
            self.assertEqual(self.client.get(reverse(name), secure=True).status_code,200)
        self.assertEqual(self.client.get("/tasks/?view=board", secure=True).status_code,200)
    def test_task_flow(self):
        self.client.force_login(self.user)
        p=Project.objects.create(title="Portal")
        response=self.client.post(reverse("task_new"),{"title":"Build API","project":p.pk,"status":"backlog","priority":"high","assignee":self.user.pk}, secure=True)
        self.assertEqual(response.status_code,302)
        task=Task.objects.get()
        self.assertContains(self.client.get("/backlog/", secure=True),"Build API")
        self.assertEqual(self.client.get(reverse("move_task",args=[task.pk]), secure=True).status_code,405)
        self.assertEqual(self.client.post(reverse("move_task",args=[task.pk]),{"status":"garbage"}, secure=True).status_code,400)
        self.client.post(reverse("move_task",args=[task.pk]),{"status":"active"}, secure=True)
        task.refresh_from_db()
        self.assertEqual(task.status,Status.ACTIVE)
        self.assertNotContains(self.client.get("/backlog/", secure=True),"Build API")
    def test_project_validation(self):
        form=ProjectForm(data={"title":"Test","status":"planned","start_date":"2026-04-02","due_date":"2026-03-01","progress":101,"monthly_roi":0})
        self.assertFalse(form.is_valid())
        self.assertIn("progress",form.errors)
        self.assertIn("due_date",form.errors)
    def test_note(self):
        self.client.force_login(self.user)
        self.client.post(reverse("note_new"),{"title":"Decision","body":"Use PostgreSQL"}, secure=True)
        self.assertEqual(Note.objects.get().author,self.user)

    def test_seed_demo_users(self):
        from django.core.management import call_command
        from io import StringIO
        User = get_user_model()
        existing = User.objects.create_superuser(username="oscar", password="original-password")
        output = StringIO()
        call_command("seed_demo_users", stdout=output, no_color=True)
        self.assertIn("already exists", output.getvalue())
        for username in ["steff","esteban"]:
            user=User.objects.get(username=username)
            password=next(line.split(": ",1)[1] for line in output.getvalue().splitlines() if line.startswith(username+": "))
            self.assertTrue(user.check_password(password))
            self.assertFalse(user.is_staff)
            self.assertFalse(user.is_superuser)
        existing.refresh_from_db()
        self.assertTrue(existing.check_password("original-password"))
        self.assertTrue(existing.is_superuser)
        second = StringIO()
        call_command("seed_demo_users", stdout=second, no_color=True)
        self.assertEqual(second.getvalue().count("already exists"),3)

    def test_branding(self):
        response = self.client.get(reverse("login"), secure=True)
        self.assertContains(response, "/static/work/logo.jpg")
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("dashboard"), secure=True), 'aria-current="page"')

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_https_redirect(self):
        self.assertEqual(self.client.get(reverse("login")).status_code, 301)
        self.assertEqual(self.client.get(reverse("login"), secure=True).status_code, 200)

    def test_multiple_project_leads(self):
        User = get_user_model()
        steff = User.objects.create_user(username="steff", first_name="Steff")
        esteban = User.objects.create_user(username="esteban", first_name="Esteban")
        self.client.force_login(self.user)
        response = self.client.get(reverse("project_new"), secure=True)
        self.assertContains(response, 'type="checkbox"')
        self.assertContains(response, "Steff")
        data = {"title":"Shared project","status":"planned","progress":0,"monthly_roi":0,"leads":[steff.pk,esteban.pk]}
        self.assertEqual(self.client.post(reverse("project_new"),data,secure=True).status_code,302)
        project = Project.objects.get(title="Shared project")
        self.assertEqual(set(project.leads.values_list("pk",flat=True)),{steff.pk,esteban.pk})
        self.assertContains(self.client.get(reverse("projects"),secure=True),"Steff")
        data["leads"] = [steff.pk,self.user.pk]
        self.assertEqual(self.client.post(reverse("project_edit",args=[project.pk]),data,secure=True).status_code,302)
        self.assertEqual(set(project.leads.values_list("pk",flat=True)),{steff.pk,self.user.pk})

    def test_project_inline_and_bulk(self):
        p=Project.objects.create(title="Inline")
        url=reverse("project_inline",args=[p.pk])
        self.assertEqual(self.client.post(url,{"field":"progress","progress":25},secure=True).status_code,302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url,{"field":"progress","progress":101},secure=True).status_code,400)
        self.assertEqual(self.client.post(url,{"field":"progress","progress":25},secure=True).status_code,200)
        self.assertEqual(self.client.post(url,{"field":"leads","leads":[self.user.pk]},secure=True).status_code,200)
        p.refresh_from_db()
        self.assertEqual(p.progress,25)
        self.assertEqual(list(p.leads.all()),[self.user])
        self.assertContains(self.client.get("/projects/?view=mine",secure=True),"Inline")
        self.assertEqual(self.client.post(reverse("project_bulk"),{"ids":[p.pk],"status":"done"},secure=True).status_code,302)
        p.refresh_from_db()
        self.assertEqual(p.status,Status.DONE)
        self.assertEqual(self.client.post(reverse("project_quick"),{"title":"Quick","status":"active"},secure=True).status_code,302)
        self.assertTrue(Project.objects.filter(title="Quick").exists())
        for view in ["all","active","mine","impact","board"]:
            self.assertEqual(self.client.get("/projects/?view="+view,secure=True).status_code,200)

    def test_import_projects(self):
        import tempfile
        from io import StringIO
        from django.core.management import call_command
        from pathlib import Path
        header="Project\tDescription\tStatus\tLead\tImpact area\tStart date\tEstimated completed date\tDecommission date\tUnits run per month\tMinutes saved per run\tMonthly hours saved\tMonthly ROI (EUR)\n"
        row="Imported\tDetails\tComplete\tAleks B\tTA\t1/Jan/26\t2/Jan/26\t\t4\t20\t1\t€ 21.50\n"
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"projects.tsv"
            p.write_text(header+row)
            call_command("import_projects",str(p),stdout=StringIO())
            self.assertFalse(Project.objects.exists())
            call_command("import_projects",str(p),apply=True,stdout=StringIO())
            project=Project.objects.get()
            self.assertEqual(str(project.monthly_roi),"21.50")
            self.assertFalse(project.leads.get().is_active)
            call_command("import_projects",str(p),apply=True,stdout=StringIO())
            self.assertEqual(Project.objects.count(),1)

    def test_compact_portfolio_views(self):
        self.client.force_login(self.user)
        Project.objects.create(title="Active work",status=Status.ACTIVE,progress=42)
        response=self.client.get("/projects/",secure=True)
        self.assertContains(response,"delivery-table")
        self.assertContains(response,"Active work")
        self.assertContains(response,'aria-label="Progress"')
        self.assertNotContains(response,'aria-label="Monthly ROI"')
        impact=self.client.get("/projects/?view=impact",secure=True)
        self.assertContains(impact,"impact-table")
        self.assertContains(impact,'aria-label="Monthly ROI"')
        self.assertContains(impact,'aria-label="Monthly hours saved"')

import json
from django.core.files.uploadedfile import SimpleUploadedFile
from .models import SavedView, PropertyDefinition, PropertyValue, ActivityLog, AutomationRule, Notification, PageBlock, Attachment
from .workspace import formula

@override_settings(ALLOWED_HOSTS=["testserver"])
class AdvancedWorkspaceTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(username="member",password="test-only")
        self.other=get_user_model().objects.create_user(username="other",password="test-only")
        self.p=Project.objects.create(title="Existing project",progress=20,status=Status.ACTIVE)
        self.p.leads.add(self.other)
        self.client.force_login(self.user)
    def mutate(self,action,**data):
        return self.client.post(reverse("workspace_mutate"),json.dumps({"action":action,**data}),content_type="application/json",secure=True)
    def test_same_member_access_and_audit(self):
        r=self.mutate("edit",id=self.p.pk,revision=0,field="progress",value=75)
        self.assertEqual(r.status_code,200,r.content)
        self.assertEqual(r.json()["row"]["progress"],75)
        self.assertEqual(ActivityLog.objects.get().before,20)
        self.assertEqual(self.mutate("edit",id=self.p.pk,revision=0,field="progress",value=10).status_code,409)
        self.client.force_login(self.other)
        self.assertEqual(self.mutate("edit",id=self.p.pk,revision=1,field="progress",value=90).status_code,200)
    def test_dynamic_properties_formula(self):
        self.assertEqual(self.mutate("property",name="Cost",kind="number").status_code,200)
        prop=PropertyDefinition.objects.get()
        self.assertEqual(self.mutate("edit",id=self.p.pk,revision=0,field=f"p_{prop.pk}",value="10").status_code,200)
        self.assertEqual(self.mutate("property",name="Annual",kind="formula",formula=f"p_{prop.pk} * 12").status_code,200)
        f=PropertyDefinition.objects.get(name="Annual")
        data=self.client.get(reverse("workspace_data"),secure=True).json()
        self.assertEqual(data["rows"][0][f"p_{f.pk}"],"120.00")
        self.assertEqual(self.mutate("property",name="Unsafe",kind="formula",formula="__import__('os')").status_code,400)
        self.assertEqual(self.mutate("edit",id=self.p.pk,revision=1,field=f"p_{f.pk}",value=2).status_code,400)
    def test_view_privacy_and_preferences(self):
        saved=self.mutate("view_save",name="Private",shared=False,config={"columns":["title"]}).json()["view"]
        shared=self.mutate("view_save",name="Shared",shared=True,config={"columns":["title"]}).json()["view"]
        self.assertEqual(self.mutate("pref",key="all",config={"columns":["title"]}).status_code,200)
        self.client.force_login(self.other)
        data=self.client.get(reverse("workspace_data"),secure=True).json()
        self.assertEqual([x["id"] for x in data["views"]],[shared["id"]])
        self.assertEqual(data["prefs"],{})
        self.assertEqual(self.mutate("view_delete",id=saved["id"]).status_code,404)
        self.assertEqual(self.mutate("view_delete",id=shared["id"]).status_code,404)
    def test_atomic_paste_and_validation(self):
        edits=[{"id":self.p.pk,"revision":0,"field":"title","value":"Updated"},{"id":self.p.pk,"revision":0,"field":"progress","value":101}]
        self.assertEqual(self.mutate("paste",edits=edits).status_code,400)
        self.p.refresh_from_db(); self.assertEqual(self.p.title,"Existing project")
        edits[1]["value"]=95
        self.assertEqual(self.mutate("paste",edits=edits).status_code,200)
        self.p.refresh_from_db(); self.assertEqual(self.p.progress,95); self.assertEqual(self.p.revision,1)
    def test_automation_and_board(self):
        self.assertEqual(self.mutate("rule",name="Completion",status="done",rule_action="progress",progress=100).status_code,200)
        self.assertEqual(self.mutate("rule",name="Notify",status="done",rule_action="notify").status_code,200)
        self.assertEqual(self.mutate("move",id=self.p.pk,revision=0,status="done",order=[self.p.pk]).status_code,200)
        self.p.refresh_from_db();self.assertEqual(self.p.progress,100);self.assertEqual(self.p.board_position,1)
        self.assertEqual(Notification.objects.get().recipient,self.other)
    def test_pages_comments_files_and_restore(self):
        url=reverse("page_action",args=[self.p.pk])
        self.assertEqual(self.client.post(url,{"action":"block","kind":"heading","text":"Documentation"},secure=True).status_code,302)
        self.assertEqual(PageBlock.objects.count(),1)
        self.assertEqual(self.client.post(url,{"action":"comment","body":"Hello @other"},secure=True).status_code,302)
        self.assertEqual(Notification.objects.get().recipient,self.other)
        self.assertEqual(self.client.post(url,{"action":"upload","file":SimpleUploadedFile("qa.txt",b"data")},secure=True).status_code,302)
        a=Attachment.objects.get()
        dl=self.client.get(reverse("attachment_download",args=[a.pk]),secure=True)
        self.assertEqual(b"".join(dl.streaming_content),b"data")
        self.assertEqual(self.client.get(reverse("project_page",args=[self.p.pk]),secure=True).status_code,200)
        self.assertEqual(self.mutate("edit",id=self.p.pk,revision=0,field="progress",value=90).status_code,200)
        log=ActivityLog.objects.filter(field="progress").first()
        self.assertEqual(self.client.post(url,{"action":"restore","id":log.pk},secure=True).status_code,302)
        self.p.refresh_from_db();self.assertEqual(self.p.progress,20)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("attachment_download",args=[a.pk]),secure=True).status_code,302)
        self.assertEqual(self.client.get(reverse("workspace_data"),secure=True).status_code,302)
    def test_excel_export(self):
        from openpyxl import load_workbook
        from io import BytesIO
        r=self.client.post(reverse("workspace_export"),json.dumps({"ids":[self.p.pk],"columns":["title","progress"]}),content_type="application/json",secure=True)
        self.assertEqual(r.status_code,200)
        wb=load_workbook(BytesIO(b"".join(r.streaming_content)))
        self.assertEqual(list(wb.active.values),[("Project","Progress"),("Existing project",20)])
    def test_legacy_update_participates_in_revision(self):
        self.assertEqual(self.client.post(reverse("project_inline",args=[self.p.pk]),{"field":"title","title":"Legacy"},secure=True).status_code,200)
        self.p.refresh_from_db();self.assertEqual(self.p.revision,1)
        self.assertEqual(ActivityLog.objects.get().after,"Legacy")
