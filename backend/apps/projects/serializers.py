from rest_framework import serializers
from .models import Customer, Project, Route


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = '__all__'


class RouteSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source='project.name', read_only=True)

    class Meta:
        model = Route
        fields = '__all__'


class ProjectSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(
        source='customer.name', read_only=True)
    # Many=true below because one project can have multiple routes
    routes = RouteSerializer(many=True, read_only=True)
    actual_revenue = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = '__all__'

# below is the actual revenue being used from trips object but not displayed, can be later on added as a feature for actual vs anticipated revenue for contracts.
    def get_actual_revenue(self, obj):
        from django.db.models import Sum
        result = obj.trips.aggregate(total=Sum('revenue'))
        return result['total'] or 0
