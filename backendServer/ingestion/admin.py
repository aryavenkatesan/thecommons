from django.contrib import admin
from unfold.admin import ModelAdmin

from events.models import Event, Tag
from ingestion.models import EventSource, RawEvent, SourceRun, StagedEvent
from ingestion.services import resolve_town
from ingestion.tasks import run_ingestion_pipeline, scrape_all_sources_task


@admin.register(EventSource)
class EventSourceAdmin(ModelAdmin):
    list_display = [
        "name",
        "source_type",
        "switched_on",
        "last_polled",
        "default_town",
        "blocked_reason_preview",
        "blocked_since",
        "event_count",
        "prompt_suffix_preview",
    ]
    list_filter = ["source_type", "active", "default_town"]
    search_fields = ["name", "url"]
    readonly_fields = ["last_polled", "created_at", "updated_at"]
    actions = ["run_ingestion_pipeline"]

    # Headed "Active", its green tick read as "healthy" on sources that were long dead.
    @admin.display(description="Switched on", boolean=True, ordering="active")
    def switched_on(self, obj):
        return obj.active

    def blocked_reason_preview(self, obj):
        return obj.blocked_reason[:40] if obj.blocked_reason else "—"

    blocked_reason_preview.short_description = "Blocked"  # type: ignore[attr-defined]

    def event_count(self, obj):
        return obj.raw_events.count()

    event_count.short_description = "# Events"  # type: ignore[attr-defined]

    def prompt_suffix_preview(self, obj):
        return obj.prompt_suffix[:40] if obj.prompt_suffix else "—"

    prompt_suffix_preview.short_description = "Prompt Suffix"  # type: ignore[attr-defined]

    @admin.action(description="Check today's sources and import now (ignores the selection)")
    def run_ingestion_pipeline(self, request, queryset):
        # Queued, not run here: a full run outlasts the web request, and only the
        # scrape worker has a browser.
        scrape_all_sources_task.delay()
        run_ingestion_pipeline.delay()
        self.message_user(
            request,
            "Started in the background. This doesn't mean it worked: "
            "look at Ingestion Health in a few minutes.",
        )


@admin.register(SourceRun)
class SourceRunAdmin(ModelAdmin):
    list_display = [
        "id",
        "source_id",
        "status",
        "trigger",
        "started_at",
        "finished_at",
        "items_fetched",
        "items_new",
        "items_duplicate",
        "error_class",
    ]
    list_filter = ["status", "trigger"]
    list_select_related = ["source"]
    search_fields = ["source__name", "error_class", "error_message"]
    readonly_fields = [field.name for field in SourceRun._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RawEvent)
class RawEventAdmin(ModelAdmin):
    list_display = ["raw_title", "source", "raw_start_datetime", "processed", "created_at"]
    list_filter = ["processed", "source"]
    search_fields = ["raw_title", "raw_description"]
    readonly_fields = ["created_at"]


@admin.register(StagedEvent)
class StagedEventAdmin(ModelAdmin):
    list_display = [
        "title",
        "location_name",
        "town",
        "start_datetime",
        "status",
        "safety_score_display",
        "price",
        "link",
        "tag_list",
        "source_name",
    ]
    list_filter = ["status"]
    search_fields = ["title", "description", "location_name"]
    readonly_fields = ["raw_event", "safety_score", "safety_notes", "created_at", "updated_at"]
    list_editable = ["status"]
    actions = ["approve_events", "reject_events"]

    def tag_list(self, obj):
        return ", ".join(obj.tags) if obj.tags else "—"

    tag_list.short_description = "Tags"  # type: ignore[attr-defined]

    def source_name(self, obj):
        return obj.raw_event.source.name if obj.raw_event else "—"

    source_name.short_description = "Source"  # type: ignore[attr-defined]

    def safety_score_display(self, obj):
        if obj.safety_score is None:
            return "—"
        return f"{obj.safety_score:.2f}"

    safety_score_display.short_description = "Safety"  # type: ignore[attr-defined]
    safety_score_display.admin_order_field = "safety_score"  # type: ignore[attr-defined]

    @admin.action(description="Approve selected events")
    def approve_events(self, request, queryset):
        approved = 0
        for staged in queryset.filter(status="pending"):
            source = staged.raw_event.source if staged.raw_event else None
            town_obj = resolve_town(staged.town, source.default_town if source else None)
            if town_obj is None:
                self.message_user(
                    request,
                    f"Skipped '{staged.title}': unknown town '{staged.town}'.",
                    level="warning",
                )
                continue
            event = Event.objects.create(
                title=staged.title,
                town=town_obj,
                date=staged.start_datetime,
                venue=staged.location_name,
                description=staged.description,
                price=staged.price,
                link=staged.link,
                source_name=source.name if source else "Community Submission",
                created_by=staged.submitted_by,
            )
            for tag_name in staged.tags:
                tag_obj, _ = Tag.objects.get_or_create(name=tag_name.strip().lower())
                event.tags.add(tag_obj)

            staged.published_event = event
            staged.status = "approved"
            staged.save()
            approved += 1
        self.message_user(request, f"Approved {approved} events.")

    @admin.action(description="Reject selected events")
    def reject_events(self, request, queryset):
        updated = queryset.filter(status="pending").update(status="rejected")
        self.message_user(request, f"Rejected {updated} events.")
