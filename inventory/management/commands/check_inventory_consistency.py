from django.core.management.base import BaseCommand
from django.db import transaction

from inventory.models import InventoryItem
from rentals.models import RentalItem


def find_inconsistencies():
    active_item_ids = set(
        RentalItem.objects.filter(rental__status='open').values_list('item_id', flat=True)
    )

    # Помечены как 'rented', но нет открытой аренды
    ghost_rented = list(
        InventoryItem.objects.filter(status='rented').exclude(id__in=active_item_ids)
    )

    # Участвуют в открытой аренде, но помечены не как 'rented'
    wrong_status = list(
        InventoryItem.objects.filter(id__in=active_item_ids).exclude(status='rented')
    )

    return ghost_rented, wrong_status


class Command(BaseCommand):
    help = 'Проверяет консистентность статусов инвентаря и опционально исправляет расхождения'

    def add_arguments(self, parser):
        parser.add_argument(
            '--fix',
            action='store_true',
            help='Автоматически исправить найденные расхождения',
        )

    def handle(self, *args, **options):
        ghost_rented, wrong_status = find_inconsistencies()

        if not ghost_rented and not wrong_status:
            self.stdout.write(self.style.SUCCESS('Расхождений не найдено. Всё консистентно.'))
            return

        if ghost_rented:
            self.stdout.write(self.style.WARNING(
                f'\nПомечены как "rented", но нет открытой аренды ({len(ghost_rented)}):'
            ))
            for item in ghost_rented:
                self.stdout.write(f'  • [{item.inventory_code}] {item}')

        if wrong_status:
            self.stdout.write(self.style.WARNING(
                f'\nУчаствуют в открытой аренде, но статус не "rented" ({len(wrong_status)}):'
            ))
            for item in wrong_status:
                self.stdout.write(f'  • [{item.inventory_code}] {item}  →  статус: {item.status}')

        if not options['fix']:
            self.stdout.write(
                '\nЗапустите с флагом --fix чтобы исправить автоматически.'
            )
            return

        with transaction.atomic():
            if ghost_rented:
                ids = [item.id for item in ghost_rented]
                InventoryItem.objects.filter(id__in=ids).update(status='available')
                self.stdout.write(self.style.SUCCESS(
                    f'\nИсправлено "rented" → "available": {len(ghost_rented)} предм.'
                ))

            if wrong_status:
                ids = [item.id for item in wrong_status]
                InventoryItem.objects.filter(id__in=ids).update(status='rented')
                self.stdout.write(self.style.SUCCESS(
                    f'Исправлено → "rented": {len(wrong_status)} предм.'
                ))
