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
    status=models.CharField(max_length=16,choices=Status.choices,default=Status.BACKLOG,db_index=True)
    priority=models.CharField(max_length=10,choices=Priority.choices,default=Priority.NORMAL)
    due_date=models.DateField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["-updated_at"]
    def __str__(self): return self.title
class Note(models.Model):
    title=models.CharField(max_length=220)
    body=models.TextField()
    author=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=["-updated_at"]
    def __str__(self): return self.title
