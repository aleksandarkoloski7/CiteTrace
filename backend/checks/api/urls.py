from django.urls import path

from checks.api import views

urlpatterns = [
    path("checks", views.CheckListView.as_view(), name="check-list"),
    path("checks/<str:check_id>", views.CheckStatusView.as_view(), name="check-status"),
    path("checks/<str:check_id>/report", views.CheckReportView.as_view(), name="check-report"),
    path("checks/<str:check_id>/export.csv", views.CheckCsvView.as_view(), name="check-csv"),
    path("health", views.HealthView.as_view(), name="health"),
]
