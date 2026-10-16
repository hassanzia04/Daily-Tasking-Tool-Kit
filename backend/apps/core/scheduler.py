"""Daily emails sent by the worker container — no cron needed.

The worker (manage.py process_documents --loop) calls run_due_jobs() about once a
minute. Each job is sent once per day at the time set in Admin → Email settings
(Oman time, settings.TIME_ZONE). If sending fails (e.g. mail server down) it is
retried every 15 minutes the same day. A day missed while the worker was down is
not sent later.

Every send claims the day in the database first, so two workers — or an old
cron line still running the management commands — never send twice.
"""
import logging
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Department, ReportConfig

log = logging.getLogger(__name__)

RETRY_AFTER = timedelta(minutes=15)


class Job:
    def __init__(self, name, prefix, enabled_field, hour_field, minute_field, run):
        self.name, self.prefix, self.run = name, prefix, run
        self.enabled_field, self.hour_field, self.minute_field = enabled_field, hour_field, minute_field

    def field(self, suffix):
        return f'{self.prefix}{suffix}'


def _send_daily_report(today):
    from apps.operations.management.commands.send_daily_report import deliver_daily_report
    cfg = ReportConfig.get()
    recipients = cfg.recipient_list()
    if not recipients:
        return 'skipped — no recipients set in Admin'
    deliver_daily_report(today, recipients)
    return f'sent to {len(recipients)} recipient(s)'


def _send_expiry_digest(today):
    from apps.documents import digest
    sent, failed = [], []
    for dept in Department.objects.filter(is_active=True):
        if not dept.recipient_list():
            continue
        try:
            done, _, _ = digest.send(dept, today)
            if done:
                sent.append(dept.name)
        except Exception as exc:
            log.exception('Expiry digest failed for %s', dept.name)
            failed.append(f'{dept.name}: {exc}')
    if failed and not sent:
        raise RuntimeError('; '.join(failed))      # nothing went out — retry later
    result = f'sent for {", ".join(sent)}' if sent else 'nothing to report'
    return result + (f' (failed: {"; ".join(failed)})' if failed else '')


def _send_service_reminders(today):
    from apps.preventive import reminders
    cfg = ReportConfig.get()
    return reminders.send(today, cfg.service_recipient_list(), cfg.service_reminder_km)


JOBS = [
    Job('daily_report', '', 'enabled', 'send_hour', 'send_minute', _send_daily_report),
    Job('expiry_digest', 'digest_', 'digest_enabled', 'digest_hour', 'digest_minute', _send_expiry_digest),
    Job('service_reminders', 'service_', 'service_enabled', 'service_hour', 'service_minute',
        _send_service_reminders),
]


def claim_day(job, today, now=None, retry=True):
    """Atomically mark today as taken for this job. False if already sent today
    (or another worker is on it / tried within the last 15 minutes)."""
    now = now or timezone.now()
    qs = ReportConfig.objects.filter(pk=ReportConfig.get().pk).filter(
        Q(**{f'{job.field("last_sent_on")}__isnull': True}) | ~Q(**{job.field('last_sent_on'): today}))
    if retry:
        qs = qs.filter(Q(**{f'{job.field("last_attempt_at")}__isnull': True})
                       | Q(**{f'{job.field("last_attempt_at")}__lte': now - RETRY_AFTER}))
    return qs.update(**{job.field('last_attempt_at'): now}) == 1


def mark_sent(job, today, note=''):
    ReportConfig.objects.filter(pk=ReportConfig.get().pk).update(
        **{job.field('last_sent_on'): today, job.field('last_error'): note})


def mark_failed(job, error):
    ReportConfig.objects.filter(pk=ReportConfig.get().pk).update(**{job.field('last_error'): str(error)[:2000]})


def run_due_jobs(now=None):
    """Send whatever is due. Returns {job name: outcome} for the jobs that ran."""
    now = now or timezone.now()
    local = timezone.localtime(now)
    today = local.date()
    cfg = ReportConfig.get()
    outcomes = {}
    for job in JOBS:
        if not getattr(cfg, job.enabled_field):
            continue
        send_at = (getattr(cfg, job.hour_field), getattr(cfg, job.minute_field))
        if (local.hour, local.minute) < send_at:
            continue
        if not claim_day(job, today, now):
            continue
        try:
            note = job.run(today)
        except Exception as exc:
            log.exception('Scheduled %s failed', job.name)
            mark_failed(job, exc)
            outcomes[job.name] = f'failed: {exc}'
            continue
        mark_sent(job, today, note if ('failed' in note or note.startswith('skipped')) else '')
        outcomes[job.name] = note
    return outcomes
