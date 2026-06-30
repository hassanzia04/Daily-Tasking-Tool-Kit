from rest_framework.routers import DefaultRouter
from .views import NationalityViewSet, DriverViewSet, DriverProjectAssignmentViewSet, DriverLeaveViewSet

router = DefaultRouter()
router.register(r'nationalities', NationalityViewSet)
router.register(r'drivers', DriverViewSet)
router.register(r'assignments', DriverProjectAssignmentViewSet)
router.register(r'leaves', DriverLeaveViewSet)

urlpatterns = router.urls
