from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
class Status(models.TextChoices):
    BACKLOG="backlog","Backlog"
    PLANNED="planned","Planned"
    ACTIVE="active","In progress"
    BLOCKED="blocked","Blocked"
    DONE="done","Complete"
    ARCHIVED="archived","Archived"
    CANCELLED="cancelled","Cancelled"
class Project(models.Model):
    title=models.CharField(max_length=220)
    description=models.TextField(blank=True)
    leads=models.ManyToManyField(settings.AUTH_USER_MODEL,blank=True,related_name="led_projects")
    status=models.CharField(max_length=16,choices=Status.choices,default=Status.PLANNED)
    start_date=models.DateField(null=True,blank=True)
    due_date=models.DateField(null=True,blank=True)
    completed_date=models.DateField(null=True,blank=True)
    decommission_date=models.DateField(null=True,blank=True)
    units_per_month=models.PositiveIntegerField(null=True,blank=True)
    minutes_per_run=models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True)
    monthly_hours_saved=models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True)
    progress=models.PositiveSmallIntegerField(default=0,validators=[MaxValueValidator(100)])
    project_type=models.CharField(max_length=100,blank=True)
    impact_area=models.CharField(max_length=200,blank=True)
    stakeholders=models.CharField(max_length=250,blank=True)
    monthly_roi=models.DecimalField(max_digits=14,decimal_places=2,default=0,null=True,blank=True,help_text="Estimated monthly ROI in EUR")
    updated_at=models.DateTimeField(auto_now=True)
    board_position=models.PositiveIntegerField(default=0)
    revision=models.PositiveIntegerField(default=0)
    class Meta:
        ordering=["-updated_at"]
    def __str__(self): return self.title
    @property
    def annual_roi(self): return self.monthly_roi*12 if self.monthly_roi is not None else None
    def clean(self):
        if self.start_date and self.due_date and self.due_date<self.start_date: raise ValidationError({"due_date":"Must be on or after start date."})
        if self.start_date and self.completed_date and self.completed_date<self.start_date: raise ValidationError({"completed_date":"Must be on or after start date."})
class Task(models.Model):
    class Priority(models.TextChoices):
        LOW="low","Low"
        NORMAL="normal","Normal"
        HIGH="high","High"
        URGENT="urgent","Urgent"
    title=models.CharField(max_length=220)
    description=models.TextField(blank=True)
    project=models.ForeignKey(Project,null=True,blank=True,on_delete=models.SET_NULL,related_name="tasks")
    assignee=models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.SET_NULL,related_name="assigned_tasks")
    parent=models.ForeignKey("self",null=True,blank=True,on_delete=models.SET_NULL,related_name="subtasks")
    status=models.CharField(max_length=16,choices=Status.choices,default=Status.BACKLOG,db_index=True)
    priority=models.CharField(max_length=10,choices=Priority.choices,default=Priority.NORMAL)
    due_date=models.DateField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["-updated_at"]
    def __str__(self): return self.title
    def clean(self):
        parent=self.parent
        seen={self.pk} if self.pk else set()
        while parent:
            if parent.pk in seen: raise ValidationError({"parent":"Subtask cycle is not allowed."})
            if parent.project_id != self.project_id: raise ValidationError({"parent":"Parent task must belong to the same project."})
            seen.add(parent.pk);parent=parent.parent
class Note(models.Model):
    title=models.CharField(max_length=220)
    body=models.TextField()
    author=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["-updated_at"]
    def __str__(self): return self.title

# Additive workspace features; the original project and task records remain intact.
class SavedView(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    shared = models.BooleanField(default=False)
    config = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

class UserViewPreference(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    key = models.CharField(max_length=80)
    config = models.JSONField(default=dict)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user","key"], name="unique_user_view_pref")]

class PropertyDefinition(models.Model):
    class Kind(models.TextChoices):
        TEXT="text","Text"
        NUMBER="number","Number"
        DATE="date","Date"
        STATUS="status","Status"
        SELECT="select","Select"
        MULTI="multi","Multi-select"
        PERSON="person","Person"
        CHECKBOX="checkbox","Checkbox"
        FORMULA="formula","Formula"
        URL="url","URL"
        RELATION="relation","Project relation"
        FILE="file","Attachment"
    name = models.CharField(max_length=100, unique=True)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    options = models.JSONField(default=list, blank=True)
    formula = models.CharField(max_length=250, blank=True)
    archived = models.BooleanField(default=False)

class PropertyValue(models.Model):
    project = models.ForeignKey(Project, related_name="custom_values", on_delete=models.CASCADE)
    property = models.ForeignKey(PropertyDefinition, on_delete=models.CASCADE)
    value = models.JSONField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["project","property"], name="unique_project_property")]

class PageBlock(models.Model):
    project = models.ForeignKey(Project, related_name="blocks", on_delete=models.CASCADE)
    kind = models.CharField(max_length=20, default="paragraph")
    text = models.TextField(blank=True)
    checked = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    class Meta:
        ordering=["position","pk"]

class Comment(models.Model):
    project = models.ForeignKey(Project, related_name="comments", on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

class ActivityLog(models.Model):
    project = models.ForeignKey(Project, related_name="activity", on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    field = models.CharField(max_length=100)
    before = models.JSONField(null=True)
    after = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=["-created_at","-pk"]

class Attachment(models.Model):
    project = models.ForeignKey(Project, related_name="attachments", on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=255)
    content = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    message = models.CharField(max_length=250)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

class AutomationRule(models.Model):
    name = models.CharField(max_length=100)
    trigger_status = models.CharField(max_length=16, choices=Status.choices)
    action = models.CharField(max_length=16, choices=[("notify","Notify leads"),("progress","Set progress")])
    progress = models.PositiveSmallIntegerField(default=100, validators=[MaxValueValidator(100)])
    enabled = models.BooleanField(default=True)
