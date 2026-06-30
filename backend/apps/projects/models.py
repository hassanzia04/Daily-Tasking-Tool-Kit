from django.db import models

# Customer → Project → Route → Trip (This is the way)


OPAL_REQUIREMENT_CHOICES = [
    ('opal_only', 'OPAL Only'),
    ('non_opal_only', 'Non-OPAL Only'),
]


class Customer(models.Model):
    name = models.CharField(max_length=200)
    onboarding_date = models.DateField()

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['name']


class Project(models.Model):
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name='projects')
    name = models.CharField(max_length=200)
    opal_requirement = models.CharField(
        max_length=20, choices=OPAL_REQUIREMENT_CHOICES)
    kickoff_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    contract_value = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True,
        help_text='Optional — agreed contract value with the customer.'
    )

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['name']


class Route(models.Model):
    project = models.ForeignKey(
        Project, on_delete=models.PROTECT, related_name='routes')
    name = models.CharField(max_length=200, help_text='e.g. Muscat → Salalah')
    estimated_distance = models.DecimalField(
        max_digits=8, decimal_places=2, help_text='Distance in km')
    revenue = models.DecimalField(
        max_digits=10, decimal_places=3, help_text='Revenue per trip on this route')

    def __str__(self):
        return f"{self.project.name} — {self.name}"

    class Meta:
        ordering = ['project', 'name']
