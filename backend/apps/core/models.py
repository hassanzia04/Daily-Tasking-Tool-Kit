from django.db import models


class ReportConfig(models.Model):
    """Singleton — always use ReportConfig.get()."""
    enabled = models.BooleanField(
        default=True,
        help_text='Whether the automated daily report cron job should send emails',
    )
    recipients = models.TextField(
        blank=True,
        default='',
        help_text='Comma-separated list of recipient email addresses',
    )
    send_hour = models.PositiveSmallIntegerField(
        default=7,
        help_text='Hour (0-23, server local time) to send the daily report',
    )
    send_minute = models.PositiveSmallIntegerField(
        default=0,
        help_text='Minute (0-59) to send the daily report',
    )

    class Meta:
        verbose_name = 'Report Configuration'

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def recipient_list(self):
        return [r.strip() for r in self.recipients.split(',') if r.strip()]


class Calendar(models.Model):
    date = models.DateField(primary_key=True)
    month = models.PositiveSmallIntegerField()
    quarter = models.PositiveSmallIntegerField()
    year = models.PositiveSmallIntegerField()
    quarter_label = models.CharField(max_length=10, help_text='e.g. Q1-2025')

    def __str__(self):
        return str(self.date)

    class Meta:
        ordering = ['date']
