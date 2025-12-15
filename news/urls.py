from django.urls import path
from .views import ClubNewsListView, NewsDetailGetView, NewsListCreateView, NewsDetailView, NewsSearchView, DashboardLatestNewsView

urlpatterns = [
    path("", NewsListCreateView.as_view(), name="news-list-create"),
    path("<uuid:pk>/", NewsDetailView.as_view(), name="news-detail"),
    path("news/<uuid:pk>/", NewsDetailGetView.as_view(), name="news-detail-get"),
    path("club/<uuid:club_id>/", ClubNewsListView.as_view(), name="club-news-list"),
    path("news-list/", NewsSearchView.as_view(), name="news-search"),
    # dashboard
    path('dashboard/latest/', DashboardLatestNewsView.as_view(), name='dashboard-latest-news'),
]
