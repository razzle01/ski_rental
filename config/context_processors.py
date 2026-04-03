from .authz import can_view_analytics, can_write_off_inventory, is_manager


def authz_context(request):
    user = request.user
    return {
        'is_manager': is_manager(user),
        'can_view_analytics': can_view_analytics(user),
        'can_write_off_inventory': can_write_off_inventory(user),
    }
