from rest_framework.routers import DefaultRouter
from .views import VehicleMakeViewSet, VehicleConfigViewSet, VehicleSubTypeViewSet, VehicleViewSet, TruckTrailerPairingViewSet

router = DefaultRouter()
router.register(r'makes', VehicleMakeViewSet)
router.register(r'configs', VehicleConfigViewSet)
router.register(r'subtypes', VehicleSubTypeViewSet)
router.register(r'vehicles', VehicleViewSet)
router.register(r'pairings', TruckTrailerPairingViewSet)

urlpatterns = router.urls
