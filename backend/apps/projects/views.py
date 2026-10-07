from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.core.permissions import OPERATIONS_PERMISSIONS
from .models import Customer, Project, Route
from .serializers import CustomerSerializer, ProjectSerializer, RouteSerializer


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = OPERATIONS_PERMISSIONS
# Bulk upload feture

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        rows = request.data
        if not isinstance(rows, list):
            return Response({'error': 'Expected a list'}, status=400)
        created = 0
        errors = []
        for i, row in enumerate(rows):
            ser = CustomerSerializer(data=row)
            if ser.is_valid():
                ser.save()
                created += 1
            else:
                errors.append({'row': i + 1, 'message': str(ser.errors)})
        return Response({'created': created, 'errors': errors})


class ProjectViewSet(viewsets.ModelViewSet):
    # Prefetched related used since each project has multiple routes (A list returns not a single field)
    queryset = Project.objects.select_related(
        'customer').prefetch_related('routes').all()
    serializer_class = ProjectSerializer
    permission_classes = OPERATIONS_PERMISSIONS

    def get_queryset(self):
        queryset = super().get_queryset()
        customer_id = self.request.query_params.get('customer')
        # only shows the projects relevant to the customer
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)
        return queryset

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        rows = request.data
        if not isinstance(rows, list):
            return Response({'error': 'Expected a list'}, status=400)
        created = 0
        errors = []
        for i, row in enumerate(rows):
            row = dict(row)
            customer_name = row.get('customer', '')
            if customer_name:
                try:
                    customer = Customer.objects.get(name__iexact=customer_name)
                    row['customer'] = customer.id
                except Customer.DoesNotExist:
                    errors.append(
                        {'row': i + 1, 'message': f'Customer "{customer_name}" not found'})
                    continue
            ser = ProjectSerializer(data=row)
            if ser.is_valid():
                ser.save()
                created += 1
            else:
                errors.append({'row': i + 1, 'message': str(ser.errors)})
        return Response({'created': created, 'errors': errors})


class RouteViewSet(viewsets.ModelViewSet):
    queryset = Route.objects.select_related('project').all()
    serializer_class = RouteSerializer
    permission_classes = OPERATIONS_PERMISSIONS

    def get_queryset(self):
        queryset = super().get_queryset()
        project_id = self.request.query_params.get('project')
        # only shows the routes relevant to the project
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        return queryset

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        rows = request.data
        if not isinstance(rows, list):
            return Response({'error': 'Expected a list'}, status=400)
        created = 0
        errors = []
        for i, row in enumerate(rows):
            ser = RouteSerializer(data=row)
            if ser.is_valid():
                ser.save()
                created += 1
            else:
                errors.append({'row': i + 1, 'message': str(ser.errors)})
        return Response({'created': created, 'errors': errors})
