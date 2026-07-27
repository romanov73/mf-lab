from django.db import models
from django.utils import timezone
from django.contrib.auth.models import AbstractUser

import web_page.models
from base import settings


class UniGroup(models.Model):
    name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.name


class User(AbstractUser):
    full_name = models.CharField(max_length=255, default="Unknown")
    is_teacher = models.BooleanField(default=False)
    uni_group = models.ForeignKey(UniGroup, on_delete=models.SET_NULL, null=True, blank=True)
    is_present = models.BooleanField(default=True)


class Course(models.Model):
    name = models.CharField(max_length=255)
    summary = models.CharField(max_length=255)
    description = models.CharField(max_length=2048)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    uni_groups = models.ManyToManyField(UniGroup)


class Task(models.Model):
    name = models.CharField(max_length=255)
    summary = models.CharField(max_length=255)
    description = models.CharField(max_length=2048)
    created_at = models.DateTimeField(default=timezone.now)

    course = models.ForeignKey(Course, on_delete=models.CASCADE)


class File(models.Model):
    path = models.CharField(max_length=255)
    file_name = models.CharField(max_length=255)

    task = models.ForeignKey(Task, on_delete=models.CASCADE, null=True)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, null=True)


class Formula(models.Model):
    expression = models.CharField(max_length=100)

    task = models.ForeignKey(Task, on_delete=models.CASCADE)


class Variable(models.Model):
    name = models.CharField(max_length=10)

    task = models.ForeignKey(Task, on_delete=models.CASCADE)


class Mapping(models.Model):
    key = models.CharField(max_length=100)
    value = models.FloatField(max_length=10)
    variable = models.ForeignKey(Variable, on_delete=models.CASCADE)


class LabAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lab_attempts")
    lab_id = models.PositiveSmallIntegerField()
    form_values = models.JSONField(default=dict)
    result_items = models.JSONField(default=list)
    graph_data = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
