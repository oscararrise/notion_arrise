import csv
from datetime import datetime
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from work.models import Project, Status

LEADS = {"Oscar":"oscar","Esteban":"esteban","Stef":"steff","Aleks B":"aleks_b","Aleks S":"aleks_s","Oana":"oana","Ramon":"ramon"}
STATES = {"In progress":Status.ACTIVE,"Complete":Status.DONE,"Archived":Status.ARCHIVED,"Cancelled":Status.CANCELLED}

def date(value):
    return datetime.strptime(value,"%d/%b/%y").date() if value else None

def number(value):
    return Decimal(value.replace("€","").replace(",","").strip()) if value.strip() else None

class Command(BaseCommand):
    help = "Import a private tab-separated project export. Dry run by default; --apply persists new projects."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--apply",action="store_true")

    @transaction.atomic
    def handle(self,*args,**options):
        User=get_user_model()
        created=skipped=0
        with open(options["file"],encoding="utf-8-sig",newline="") as source:
            for index,row in enumerate(csv.DictReader(source,delimiter="\t"),2):
                try:
                    title=row["Project"].strip()
                    if not title: raise ValueError("Missing title")
                    if Project.objects.filter(title__iexact=title).exists():
                        skipped+=1
                        self.stdout.write(f"SKIP {title}")
                        continue
                    status=STATES[row["Status"].strip()]
                    start=date(row["Start date"])
                    due=date(row["Estimated completed date"])
                    description=row["Description"].strip()
                    if start and due and due<start:
                        description+=(f"\nImported target date: {due.isoformat()} (before start date; needs review).")
                        self.stdout.write(f"WARNING: {title}: target before start; recorded in description, target left blank.")
                        due=None
                    project=Project(title=title,description=description,status=status,impact_area=row["Impact area"].strip(),start_date=start,due_date=due,decommission_date=date(row["Decommission date"]),units_per_month=number(row["Units run per month"]),minutes_per_run=number(row["Minutes saved per run"]),monthly_hours_saved=number(row["Monthly hours saved"]),monthly_roi=number(row["Monthly ROI (EUR)"]),progress=100 if status==Status.DONE else 0)
                    project.full_clean()
                    project.save()
                    for lead in row["Lead"].split(","):
                        lead=lead.strip()
                        if not lead: continue
                        username=LEADS[lead]
                        user=User.objects.filter(username__iexact=username).first()
                        if user is None:
                            user=User.objects.create_user(username=username,first_name=lead,is_active=False)
                        project.leads.add(user)
                    created+=1
                except (KeyError,ValueError,TypeError,ArithmeticError) as exc:
                    raise CommandError(f"Row {index}: {exc}") from exc
        self.stdout.write(f"Projects prepared: {created}; existing skipped: {skipped}")
        if not options["apply"]:
            transaction.set_rollback(True)
            self.stdout.write("Dry run: no changes saved. Repeat with --apply to import.")
