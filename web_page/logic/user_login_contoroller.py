import django.contrib.auth
from django.contrib.auth import authenticate
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse


def login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        next_page = request.GET.get('next')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            django.contrib.auth.login(request, user)
            if next_page:
                return redirect(next_page)
            return redirect(reverse('main'))
        else:
            return render(request, 'login.html', {'message': 'Неверный логин или пароль'})
    return render(request, 'login.html')


@login_required
def logout(request):
    django.contrib.auth.logout(request)
    return redirect(reverse('login'))
