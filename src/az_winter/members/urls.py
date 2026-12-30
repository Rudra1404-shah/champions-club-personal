from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("plans", views.PlanViewSet, basename="plan")
router.register("members", views.MemberViewSet, basename="member")
router.register("memberships", views.MembershipViewSet, basename="membership")
urlpatterns = router.urls
