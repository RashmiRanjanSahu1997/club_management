from django.urls import path
from .views import EventListView, EventDetailView, EventRegistrationCreateView, EventRegistrationUpdateView, ClubEventListView, EventCancelRegistrationView, EventCreateView, EventUpdateView, EventDeleteView, DashboardUpcomingEventsView

urlpatterns = [
    # event views
    path("events-list/", EventListView.as_view(), name="event-list"),
    path("event-details/<uuid:event_id>/", EventDetailView.as_view(), name="event-detail"),
    path("list-club-events/<uuid:club_id>/", ClubEventListView.as_view(), name="club-events-list"),

    # event register 
    path("registrations/create/", EventRegistrationCreateView.as_view(), name="registration-create"),
    path("registrations/update/", EventRegistrationUpdateView.as_view(), name="registration-update"),
    path("registration/cancel/", EventCancelRegistrationView.as_view(), name="registration-cancel"),

    # event create
    path("create/", EventCreateView.as_view(), name="event-create"),
    # event update
    path("update-event/<uuid:event_id>/", EventUpdateView.as_view(), name="event-update"),
    #event delete
    path("delete-event/<uuid:event_id>/", EventDeleteView.as_view(), name="event-delete"),

    # dashboard
    path('dashboard/upcoming/', DashboardUpcomingEventsView.as_view(), name='dashboard-upcoming-events'),
]
