"""Read-only admin views, so checks can be inspected during a demo."""

from __future__ import annotations

from django.contrib import admin
from django.http import HttpRequest

from checks.models import Check, CheckEvent, Citation, Reference


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False
    show_change_link = True

    def get_readonly_fields(self, request: HttpRequest, obj: object = None) -> list[str]:
        return list(self.fields or [])

    def has_add_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False


class ReferenceInline(ReadOnlyInline):
    model = Reference
    fields = ("ref_id", "title", "verdict", "exists", "source_database", "match_score")


class CheckEventInline(ReadOnlyInline):
    model = CheckEvent
    fields = ("created_at", "message")
    show_change_link = False


class CitationInline(ReadOnlyInline):
    model = Citation
    fields = ("marker", "section", "page", "verdict", "reason")


@admin.register(Check)
class CheckAdmin(ReadOnlyAdmin):
    list_display = (
        "id",
        "original_filename",
        "status",
        "percentage",
        "current_step",
        "created_at",
    )
    list_filter = ("status", "current_step", "created_at")
    search_fields = ("id", "original_filename", "title")
    date_hierarchy = "created_at"
    inlines = [ReferenceInline, CheckEventInline]


@admin.register(Reference)
class ReferenceAdmin(ReadOnlyAdmin):
    list_display = ("ref_id", "title", "check_run", "verdict", "exists", "source_database")
    list_filter = ("verdict", "exists", "source_database")
    search_fields = ("title", "raw", "doi", "check_run__id")
    list_select_related = ("check_run",)
    inlines = [CitationInline]


@admin.register(Citation)
class CitationAdmin(ReadOnlyAdmin):
    list_display = ("marker", "reference", "section", "page", "verdict")
    list_filter = ("verdict", "section")
    search_fields = ("sentence", "reference__title")
    list_select_related = ("reference",)


@admin.register(CheckEvent)
class CheckEventAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "check_run", "message")
    search_fields = ("message", "check_run__id")
    list_select_related = ("check_run",)
