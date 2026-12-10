from django.shortcuts import redirect


class FlaskCsrfFieldCompatibilityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == 'POST':
            form_token = request.POST.get('_csrf_token')
            if form_token and not request.POST.get('csrfmiddlewaretoken'):
                post_data = request.POST.copy()
                post_data['csrfmiddlewaretoken'] = form_token
                request.POST = post_data

            header_token = request.META.get('HTTP_X_CSRF_TOKEN')
            if header_token and not request.META.get('HTTP_X_CSRFTOKEN'):
                request.META['HTTP_X_CSRFTOKEN'] = header_token

        return self.get_response(request)


class AdminSessionRedirectMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if path.startswith('/admin/') and path not in ('/admin/login', '/admin/login/'):
            if not request.session.get('admin'):
                request.session['admin_next'] = request.get_full_path()
                return redirect('admin_login')
        return self.get_response(request)
