from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.drivers.models import Driver, DriverLeave


class Command(BaseCommand):
    help = 'Sync driver statuses based on active leave records'

    def handle(self, *args, **options):
        today = timezone.localdate()

        # Set to on_leave if today falls within a leave period
        on_leave_ids = DriverLeave.objects.filter(
            start_date__lte=today,
            end_date__gte=today,
        ).values_list('driver_id', flat=True)

        activated = Driver.objects.filter(
            pk__in=on_leave_ids
        ).exclude(status='on_leave').update(status='on_leave')

        # Revert to active if leave has ended and driver is still marked on_leave
        still_on_leave_ids = set(on_leave_ids)
        reverted = Driver.objects.filter(
            status='on_leave'
        ).exclude(pk__in=still_on_leave_ids).update(status='active')

        self.stdout.write(
            f'Leave sync complete: {activated} set to on_leave, {reverted} reverted to active'
        )
