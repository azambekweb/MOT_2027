from django.urls import path

from . import views


urlpatterns = [
    path('', views.index, name='index'),
    path('admin/', views.admin_dashboard, name='admin_root'),
    path('student/login', views.student_login, name='student_login'),
    path('student/dashboard', views.student_dashboard, name='student_dashboard'),
    path('student/start_test/<int:test_id>', views.start_test, name='start_test'),
    path('student/take_test/<int:attempt_id>', views.take_test, name='take_test'),
    path('student/save_answers/<int:attempt_id>', views.save_answers, name='save_answers'),
    path('student/submit_test/<int:attempt_id>', views.submit_test, name='submit_test'),
    path('student/results', views.student_results, name='student_results'),
    path('student/logout', views.student_logout, name='student_logout'),
    path('admin/login', views.admin_login, name='admin_login'),
    path('admin/login/', views.admin_login, name='admin_login_slash'),
    path('admin/dashboard', views.admin_dashboard, name='admin_dashboard'),
    path('admin/dashboard/', views.admin_dashboard, name='admin_dashboard_slash'),
    path('admin/students', views.admin_students, name='admin_students'),
    path('admin/students/', views.admin_students, name='admin_students_slash'),
    path('admin/delete_student/<int:student_id>', views.delete_student, name='delete_student'),
    path('admin/delete_group/<str:group_name>', views.delete_group, name='delete_group'),
    path('admin/delete_all_students', views.delete_all_students, name='delete_all_students'),
    path('admin/export_students', views.export_students, name='export_students'),
    path('admin/create_group', views.create_group, name='create_group'),
    path('admin/create_test', views.create_test, name='create_test'),
    path('admin/tests', views.test_list, name='test_list'),
    path('admin/view_test/<int:test_id>', views.view_test, name='view_test'),
    path('admin/toggle_test/<int:test_id>', views.toggle_test, name='toggle_test'),
    path('admin/delete_test/<int:test_id>', views.delete_test, name='delete_test'),
    path('admin/set_group_test', views.set_group_test, name='set_group_test'),
    path('admin/get_group_test/<str:group_name>', views.get_group_test, name='get_group_test'),
    path('admin/delete_student_ajax/<int:student_id>', views.delete_student_ajax, name='delete_student_ajax'),
    path('admin/delete_group_ajax', views.delete_group_ajax, name='delete_group_ajax'),
    path('admin/logout', views.admin_logout, name='admin_logout'),
]
