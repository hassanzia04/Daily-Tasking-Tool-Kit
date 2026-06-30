from rest_framework.routers import DefaultRouter
from .views import CustomerViewSet, ProjectViewSet, RouteViewSet

router = DefaultRouter()
router.register(r'customers', CustomerViewSet)
router.register(r'projects', ProjectViewSet)
router.register(r'routes', RouteViewSet)

urlpatterns = router.urls
