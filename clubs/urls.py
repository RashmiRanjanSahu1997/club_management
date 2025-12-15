from django.urls import path
from .views import AddClubMemberView, AddOrInviteClubAdminView, AllClubsAggregateView, AppManageGetView, AppManageView, ClubCreateView, ClubDetailView, ClubEditWithAdminsViewnew,ClubListView, ActivateClubView, ClubMemberListView, ClubMemberStatusUpdateView, ClubWithAdminsCreateViewnew, DeactivateClubView, ClubWithAdminsCreateView, RequestJoinClubView, AppManagementView, ClubEditWithAdminsView, ClubDeleteWithAdminCleanupView, ClubsByAdminView, ClubAdminPermissionsView, ClubDetailWithMembershipView, SearchMemberView, AddClubAdminView, ClubAdminDetailView, ClubAdminPermissionUpdateView, ClubAdminDeleteView, ClubAdminsListView, UserClubMembershipsView, ClubVisibilityUpdateView
from .views import AppManageView, ClubCreateView, ClubDetailView,ClubListView, ActivateClubView, ClubMemberDeleteView, ClubMemberEditView, ClubMemberListView, ClubMemberStatusUpdateView, DeactivateClubView, ClubWithAdminsCreateView, MemberDetailView, RequestJoinClubView, AppManagementView, ClubEditWithAdminsView, ClubDeleteWithAdminCleanupView, ClubsByAdminView, ClubAdminPermissionsView, ClubDetailWithMembershipView, SearchMemberView, AddClubAdminView, ClubAdminDetailView, ClubAdminPermissionUpdateView, ClubAdminDeleteView, ClubAdminsListView, DashboardMemberAnalyticsView

urlpatterns = [
    path("create/", ClubCreateView.as_view(), name="club-create"),
    path("view/<uuid:club_id>/", ClubDetailView.as_view(), name="club-view"),
    path("edit/<uuid:club_id>/", ClubDetailView.as_view(), name="club-edit"),
    path("delete/<uuid:club_id>/", ClubDetailView.as_view(), name="club-delete"),
    path("list-clubs/", ClubListView.as_view(), name="club-list"),
    path("activate/<uuid:club_id>/", ActivateClubView.as_view(), name="club-activate"),
    path("deactivate/<uuid:club_id>/", DeactivateClubView.as_view(), name="club-deactivate"),
    path("create-with-admins/", ClubWithAdminsCreateViewnew.as_view(), name="club-create-with-admins"),
    path("<str:club_id>/members/", ClubMemberListView.as_view(), name="club-members"),
    path("<uuid:club_id>/members/<uuid:member_id>/status/", ClubMemberStatusUpdateView.as_view(), name="club-member-status"),
    path("<uuid:club_id>/join/", RequestJoinClubView.as_view(), name="club-join-request"),
    path("manage-app/<uuid:club_id>/", AppManagementView.as_view(), name="club-manage"),
    path("edit-with-admins/<uuid:club_id>/", ClubEditWithAdminsViewnew.as_view(), name="club-edit-with-admins"),
    path("delete-with-admins/<uuid:club_id>/", ClubDeleteWithAdminCleanupView.as_view(), name="club-delete-with-admins"),
    path("by-admin/", ClubsByAdminView.as_view(), name="clubs-by-admin"),
    path("perms-by-club/<uuid:club_id>/", ClubAdminPermissionsView.as_view(), name="club-admin-permissions"),
    path("detail-with-membership/<uuid:club_id>/", ClubDetailWithMembershipView.as_view(), name="club-detail-with-membership"),
    path("members-list/", SearchMemberView.as_view(), name="search-members"),
    path("app-management/", AppManageView.as_view(), name="app-management"),
    path("get-app-management/", AppManageGetView.as_view(), name="get-app-management"),
    path("add-admin-old/<uuid:club_id>/", AddClubAdminView.as_view(), name="club-add-admin-old"),
    path("admin-detail/<uuid:club_id>/<uuid:user_id>/", ClubAdminDetailView.as_view(), name="club-admin-detail"),
    path("admin-detail/<uuid:club_id>/<uuid:user_id>/permissions/", ClubAdminPermissionUpdateView.as_view(), name="club-admin-permission-update"),
    path("admin-detail/<uuid:club_id>/<uuid:user_id>/delete/", ClubAdminDeleteView.as_view(), name="club-admin-delete"),
    path("get-club-admins/<uuid:club_id>/", ClubAdminsListView.as_view(), name="get-club-admins"),
    path("my-memberships/", UserClubMembershipsView.as_view(), name="user-club-memberships"),
    path("<uuid:club_id>/members/<uuid:member_id>/edit/", ClubMemberEditView.as_view(), name="club-member-edit"),
    path("<uuid:club_id>/members/<uuid:member_id>/delete/", ClubMemberDeleteView.as_view(), name="club-member-delete"),
    path("members/<uuid:member_id>/", MemberDetailView.as_view(), name="member-detail"),
    path('add-member/', AddClubMemberView.as_view(), name='add-club-member'),

    # member analytics dashboard
    path('dashboard/member-analytics/', DashboardMemberAnalyticsView.as_view(), name='dashboard-member-analytics'),
    # app visibility/club visibility
    path("visibility/", ClubVisibilityUpdateView.as_view(), name="club-visibility-update"),
    path("add-admin/<uuid:club_id>/", AddOrInviteClubAdminView.as_view(), name="club-add-admin"),
    path("api/v1/clubs/aggregate/", AllClubsAggregateView.as_view(), name="club-aggregate"),

]
