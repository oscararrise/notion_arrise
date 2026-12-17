from django import forms
from .models import Project,Task,Note
class LeadChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        return user.get_full_name() or user.username

class ProjectForm(forms.ModelForm):
    leads = LeadChoiceField(
        queryset=Project._meta.get_field("leads").remote_field.model.objects.order_by("first_name", "username"),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "lead-picker"}),
        help_text="Select one or more project leads.",
    )
    class Meta:
        model=Project
        exclude=["updated_at","board_position","revision"]
        widgets={k: forms.DateInput(attrs={"type":"date"},format="%Y-%m-%d") for k in ["start_date","due_date","completed_date","decommission_date"]}
class TaskForm(forms.ModelForm):
    class Meta:
        model=Task
        exclude=["created_at","updated_at"]
        widgets={"due_date":forms.DateInput(attrs={"type":"date"},format="%Y-%m-%d")}
class NoteForm(forms.ModelForm):
    class Meta:
        model=Note
        fields=["title","body"]
