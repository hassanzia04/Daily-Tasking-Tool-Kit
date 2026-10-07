from django.contrib import admin

from .models import Document, DocumentEndorsement, DocumentType, SourceFile


@admin.register(DocumentType)
class DocumentTypeAdmin(admin.ModelAdmin):
    list_display = ['name', 'applies_to', 'opal_only', 'expiry_rule', 'warning_days', 'blocks_trips', 'is_active']
    list_filter = ['applies_to', 'opal_only', 'is_active']


class EndorsementInline(admin.TabularInline):
    model = DocumentEndorsement
    extra = 0


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'document_type', 'number', 'expiry_date', 'is_current', 'created_by']
    list_filter = ['document_type', 'is_current']
    search_fields = ['number', 'driver__full_name', 'vehicle__reg_no']
    inlines = [EndorsementInline]


@admin.register(SourceFile)
class SourceFileAdmin(admin.ModelAdmin):
    list_display = ['original_name', 'status', 'page_count', 'uploaded_by', 'created_at']
    list_filter = ['status']
    exclude = ['suggestions', 'pages']
