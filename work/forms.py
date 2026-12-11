from django import forms
from .models import Project,Task,Note
class ProjectForm(forms.ModelForm):
    class Meta:
        model=Project
        exclude=["updated_at"]
        widgets={k: forms.DateInput(attrs={"type":"date"},format="%Y-%m-%d") for k in ["start_date","due_date","completed_date"]}
class TaskForm(forms.ModelForm):
    class Meta:
        model=Task
        exclude=["created_at","updated_at"]
        widgets={"due_date":forms.DateInput(attrs={"type":"date"},format="%Y-%m-%d")}
class NoteForm(forms.ModelForm):
    class Meta:
        model=Note
        fields=["title","body"]
