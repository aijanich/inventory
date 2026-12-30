from django.http import Http404

from .models import ClientProfile


def client_filter(request):
    clients = (
        ClientProfile.objects.select_related("user")
        .exclude(user__is_staff=True)
        .order_by("user__username")
    )
    requested = request.GET.get("client")
    if requested and not any(str(client.pk) == requested for client in clients):
        raise Http404
    return clients, requested
