"""One-shot seeding of demo rental history for project defense.

Generates historical closed rentals over the last 90 days plus a handful of
cancelled and currently-open rentals, so that analytics dashboards and the
rentals list have plausible data to show.

Run from inside the web container:
    docker compose exec -T web python manage.py seed_demo_rentals

Flags:
    --closed N        target number of closed rentals to add (default 120)
    --cancelled N     number of cancelled rentals to add (default 6)
    --open N          number of currently-open rentals to add (default 3)
    --clear-demo      delete previously-seeded demo data before generating
"""

import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from customers.constants import COUNTRY_PHONE_RULES
from customers.models import Customer
from inventory.models import InventoryItem
from rentals.models import Rental, RentalItem
from rentals.services import calculate_charge_breakdown, calculate_total_price


DEMO_PHONE_PREFIX = '9990'  # demo customers use this 4-digit prefix in local phone

DEPOSIT_TYPES = ['passport', 'driver_license', 'other']
DEPOSIT_WEIGHTS = [70, 25, 5]

FIRST_NAMES_M = [
    'Александр', 'Дмитрий', 'Максим', 'Сергей', 'Андрей', 'Алексей', 'Артём',
    'Илья', 'Кирилл', 'Михаил', 'Никита', 'Матвей', 'Роман', 'Егор', 'Арсений',
    'Иван', 'Денис', 'Евгений', 'Даниил', 'Тимофей', 'Владислав', 'Павел',
]
FIRST_NAMES_F = [
    'Анна', 'Мария', 'Елена', 'Ольга', 'Наталья', 'Татьяна', 'Светлана',
    'Виктория', 'Юлия', 'Дарья', 'Полина', 'Анастасия', 'Екатерина', 'Алина',
    'Ксения', 'София', 'Валерия', 'Маргарита', 'Алиса', 'Вероника',
]
LAST_NAMES = [
    'Иванов', 'Петров', 'Смирнов', 'Кузнецов', 'Попов', 'Соколов', 'Лебедев',
    'Козлов', 'Новиков', 'Морозов', 'Волков', 'Соловьёв', 'Васильев', 'Зайцев',
    'Павлов', 'Семёнов', 'Голубев', 'Виноградов', 'Богданов', 'Воробьёв',
    'Фёдоров', 'Михайлов', 'Беляев', 'Тарасов', 'Белов', 'Комаров', 'Орлов',
    'Киселёв', 'Макаров', 'Андреев', 'Ковалёв', 'Ильин', 'Гусев',
]

ADJUSTMENT_COMMENTS = [
    'Скидка постоянному клиенту',
    'Промокод -10%',
    'Лояльность за повторную аренду',
    'Корпоративный клиент',
    'Бонус за раннее возвращение',
]


def local_dt(year, month, day, hour, minute=0):
    tz = timezone.get_current_timezone()
    return timezone.make_aware(datetime(year, month, day, hour, minute), tz)


def weighted_choice(values, weights):
    return random.choices(values, weights=weights, k=1)[0]


class Command(BaseCommand):
    help = 'Seed demo rental history for project defense.'

    def add_arguments(self, parser):
        parser.add_argument('--closed', type=int, default=120)
        parser.add_argument('--cancelled', type=int, default=6)
        parser.add_argument('--open', type=int, default=3, dest='open_count')
        parser.add_argument('--clear-demo', action='store_true', default=False)

    def handle(self, *args, **opts):
        random.seed(42)

        if opts['clear_demo']:
            self._clear_demo()

        self._prepare_customers()
        customers = list(Customer.objects.all())
        if not customers:
            self.stdout.write(self.style.ERROR('No customers in DB. Aborting.'))
            return

        items_by_kind = self._group_items_by_kind()
        if not items_by_kind:
            self.stdout.write(self.style.ERROR('No inventory items in DB. Aborting.'))
            return

        today = timezone.localdate()

        closed_target = opts['closed']
        cancelled_target = opts['cancelled']
        open_target = opts['open_count']

        # Build a date distribution skewed toward recent days for closed rentals.
        date_pool = self._build_date_pool(today, closed_target)

        created_closed = 0
        for d in date_pool:
            try:
                self._create_closed_rental(d, customers, items_by_kind)
                created_closed += 1
            except Exception as exc:  # noqa: BLE001 — keep going on isolated failures
                self.stdout.write(self.style.WARNING(f'  skip {d}: {exc}'))

        created_cancelled = 0
        for _ in range(cancelled_target):
            d = today - timedelta(days=random.randint(1, 80))
            try:
                self._create_cancelled_rental(d, customers, items_by_kind)
                created_cancelled += 1
            except Exception as exc:  # noqa: BLE001
                self.stdout.write(self.style.WARNING(f'  cancel skip: {exc}'))

        created_open = 0
        for _ in range(open_target):
            try:
                self._create_open_rental(today, customers, items_by_kind)
                created_open += 1
            except Exception as exc:  # noqa: BLE001
                self.stdout.write(self.style.WARNING(f'  open skip: {exc}'))

        self.stdout.write(self.style.SUCCESS(
            f'Seeded: closed={created_closed}, cancelled={created_cancelled}, open={created_open}'
        ))

    # ------------------------------------------------------------------ helpers

    def _clear_demo(self):
        """Delete only demo-seeded rentals/customers (those touched via demo prefix)."""
        demo_customers = Customer.objects.filter(phone__startswith=DEMO_PHONE_PREFIX)
        demo_rental_ids = list(Rental.objects.filter(customer__in=demo_customers).values_list('id', flat=True))
        RentalItem.objects.filter(rental_id__in=demo_rental_ids).delete()
        Rental.objects.filter(id__in=demo_rental_ids).delete()
        demo_customers.delete()
        self.stdout.write(self.style.WARNING(f'Cleared demo data: {len(demo_rental_ids)} rentals'))

    def _prepare_customers(self, target_new=30):
        existing_demo = Customer.objects.filter(phone__startswith=DEMO_PHONE_PREFIX).count()
        to_create = max(0, target_new - existing_demo)

        countries = list(COUNTRY_PHONE_RULES.keys())
        country_weights = [50, 12, 8, 4, 4, 4, 4, 3, 3, 4, 4]  # ru dominates

        used_phones = set(
            Customer.objects.values_list('phone', flat=True)
        )

        seq = existing_demo
        created = 0
        attempts = 0
        while created < to_create and attempts < to_create * 10:
            attempts += 1
            country = weighted_choice(countries, country_weights)
            rules = COUNTRY_PHONE_RULES[country]
            local_digits = rules['local_digits']
            # local phone: DEMO_PHONE_PREFIX + sequential pad to local_digits length
            tail_len = local_digits - len(DEMO_PHONE_PREFIX)
            if tail_len < 1:
                continue
            phone = f"{DEMO_PHONE_PREFIX}{(seq + 1):0{tail_len}d}"
            seq += 1
            if phone in used_phones:
                continue
            used_phones.add(phone)

            is_female = random.random() < 0.4
            first = random.choice(FIRST_NAMES_F if is_female else FIRST_NAMES_M)
            last = random.choice(LAST_NAMES) + ('а' if is_female else '')
            Customer.objects.create(
                name=f'{first} {last}',
                country=country,
                phone_code=rules['code'],
                phone=phone,
                additional_info=random.choice(['', '', '', 'VIP', 'Постоянный клиент']),
                height_cm=random.randint(155, 195),
                shoe_size=random.randint(36, 46),
            )
            created += 1

        self.stdout.write(f'Customers: created {created} demo ones, total now {Customer.objects.count()}')

    def _group_items_by_kind(self):
        groups = {}
        for item in InventoryItem.objects.exclude(status='written_off'):
            groups.setdefault(item.kind, []).append(item)
        return groups

    def _build_date_pool(self, today, total):
        """Return a list of dates of length `total`, skewed toward recent days."""
        pool = []
        # ~30% in last 7 days, ~40% in 8-30 days, ~30% in 31-90 days
        bucket_sizes = [int(total * 0.30), int(total * 0.40)]
        bucket_sizes.append(total - sum(bucket_sizes))
        for n, (low, high) in zip(bucket_sizes, [(0, 6), (7, 29), (30, 89)]):
            for _ in range(n):
                pool.append(today - timedelta(days=random.randint(low, high)))
        random.shuffle(pool)
        return pool

    def _pick_items(self, items_by_kind, used_open_item_ids=None):
        """Pick a plausible combo of items. Returns list of InventoryItem instances."""
        combos = [
            ('ski_set', 40),
            ('ski_full', 18),
            ('snowboard_set', 22),
            ('snowboard_full', 8),
            ('accessory_only', 6),
            ('boots_only', 6),
        ]
        names, weights = zip(*combos)
        combo = random.choices(names, weights=weights, k=1)[0]

        wanted = {
            'ski_set':       ['ski', 'boots', 'poles'],
            'ski_full':      ['ski', 'boots', 'poles', 'helmet', 'goggles'],
            'snowboard_set': ['snowboard', 'snowboard_boots'],
            'snowboard_full':['snowboard', 'snowboard_boots', 'helmet', 'goggles'],
            'accessory_only':[random.choice(['helmet', 'goggles'])],
            'boots_only':    ['boots'],
        }[combo]

        chosen = []
        for kind in wanted:
            pool = items_by_kind.get(kind) or []
            if used_open_item_ids is not None:
                pool = [it for it in pool if it.id not in used_open_item_ids]
            if not pool:
                continue
            chosen.append(random.choice(pool))
        return chosen

    def _random_start_time(self):
        """Pick a start time within working hours, weighted by typical demand."""
        # hour buckets with weights — peak morning/midday, second peak evening
        hours = list(range(8, 23))  # 8..22
        weights = [3, 8, 14, 16, 14, 10, 8, 6, 5, 4, 4, 6, 8, 7, 5]
        h = random.choices(hours, weights=weights, k=1)[0]
        m = random.choice([0, 10, 15, 20, 30, 40, 45, 50])
        return time(h, m)

    def _random_duration(self):
        """Pick a duration in (days, extra_minutes). extra_minutes can be negative
        to exercise the grace path / sub-24h returns."""
        days = random.choices([1, 2, 3, 4, 5, 7], weights=[45, 25, 14, 8, 5, 3], k=1)[0]
        # Sprinkle some grace-eligible (just over 24h) and same-day-evening cases
        extra = random.choices(
            [-180, -60, 0, 30, 50, 120, 240, 600],
            weights=[10, 14, 22, 16, 14, 12, 8, 4],
            k=1,
        )[0]
        return days, extra

    def _safe_end(self, start_local, days, extra_minutes):
        """Compute end_local that is within 08:00..22:59 on the end date."""
        end_local = start_local + timedelta(days=days, minutes=extra_minutes)
        end_t = end_local.time()
        if end_t < time(8, 0):
            end_local = end_local.replace(hour=9, minute=random.randint(0, 50))
        elif end_t >= time(23, 0):
            end_local = end_local.replace(hour=22, minute=random.randint(0, 55))
        return end_local

    def _create_closed_rental(self, d: date, customers, items_by_kind):
        customer = random.choice(customers)
        start_time = self._random_start_time()
        start_local = local_dt(d.year, d.month, d.day, start_time.hour, start_time.minute)
        days, extra = self._random_duration()
        end_local = self._safe_end(start_local, days, extra)

        # Same-day evening return scenario: occasionally clamp.
        if start_time.hour >= 19 and random.random() < 0.4:
            end_hour = random.randint(start_time.hour + 1, 22)
            end_local = start_local.replace(hour=end_hour, minute=random.randint(0, 55))

        # Ensure end is in the past (today is today; if d is today, push end into past today).
        now_local = timezone.localtime(timezone.now())
        if end_local > now_local:
            return  # skip if cannot place a closed rental in the past

        items = self._pick_items(items_by_kind)
        if not items:
            return

        deposit = weighted_choice(DEPOSIT_TYPES, DEPOSIT_WEIGHTS)

        with transaction.atomic():
            rental = Rental.objects.create(
                customer=customer,
                deposit_type=deposit,
                start_at=start_local,
                end_at=end_local,
                status='closed',
            )
            RentalItem.objects.bulk_create(
                [RentalItem(rental=rental, item=it) for it in items]
            )

            breakdown = calculate_charge_breakdown(rental.start_at, rental.end_at)
            daily_total = sum((Decimal(it.price_day) for it in items), Decimal('0.00'))
            total = Decimal(breakdown['charged_days']) * daily_total
            breakdown.update({
                'start_at': timezone.localtime(rental.start_at).isoformat(),
                'end_at': timezone.localtime(rental.end_at).isoformat(),
                'daily_price_total': str(daily_total),
                'total_price': str(total),
            })
            rental.total_price = total
            rental.breakdown = breakdown

            # ~10% of closed rentals get adjusted_price (discount)
            if random.random() < 0.10 and total > 0:
                discount = Decimal(random.choice(['0.85', '0.90', '0.95']))
                rental.adjusted_price = (total * discount).quantize(Decimal('0.01'))
                rental.adjusted_price_comment = random.choice(ADJUSTMENT_COMMENTS)

            rental.save()

            # Backdate created_at to align with analytics period filters.
            created_at = start_local - timedelta(minutes=random.randint(2, 25))
            Rental.objects.filter(pk=rental.pk).update(created_at=created_at)

    def _create_cancelled_rental(self, d: date, customers, items_by_kind):
        customer = random.choice(customers)
        start_time = self._random_start_time()
        start_local = local_dt(d.year, d.month, d.day, start_time.hour, start_time.minute)
        items = self._pick_items(items_by_kind)
        if not items:
            return
        deposit = weighted_choice(DEPOSIT_TYPES, DEPOSIT_WEIGHTS)

        with transaction.atomic():
            rental = Rental.objects.create(
                customer=customer,
                deposit_type=deposit,
                start_at=start_local,
                end_at=None,
                status='cancelled',
            )
            RentalItem.objects.bulk_create(
                [RentalItem(rental=rental, item=it) for it in items]
            )
            created_at = start_local - timedelta(minutes=random.randint(2, 25))
            Rental.objects.filter(pk=rental.pk).update(created_at=created_at)

    def _create_open_rental(self, today, customers, items_by_kind):
        customer = random.choice(customers)
        # Open rental started in the last 0-2 days within working hours
        days_ago = random.randint(0, 2)
        start_date = today - timedelta(days=days_ago)
        start_time = self._random_start_time()
        start_local = local_dt(start_date.year, start_date.month, start_date.day,
                               start_time.hour, start_time.minute)
        # Ensure start is in the past
        now_local = timezone.localtime(timezone.now())
        if start_local >= now_local:
            start_local = now_local - timedelta(hours=random.randint(1, 6))
            # Clamp to working hours
            if start_local.time() < time(8, 0):
                start_local = start_local.replace(hour=10, minute=0)
            if start_local.time() >= time(23, 0):
                start_local = start_local.replace(hour=20, minute=0)

        # Pick only currently-available items so we can mark them rented.
        available_by_kind = {
            kind: [it for it in lst if it.status == 'available']
            for kind, lst in items_by_kind.items()
        }
        items = self._pick_items(available_by_kind)
        if not items:
            return

        deposit = weighted_choice(DEPOSIT_TYPES, DEPOSIT_WEIGHTS)

        with transaction.atomic():
            rental = Rental.objects.create(
                customer=customer,
                deposit_type=deposit,
                start_at=start_local,
                end_at=None,
                status='open',
            )
            RentalItem.objects.bulk_create(
                [RentalItem(rental=rental, item=it) for it in items]
            )
            InventoryItem.objects.filter(id__in=[it.id for it in items]).update(status='rented')
            # refresh in-memory status so subsequent open rentals don't double-book
            for it in items:
                it.status = 'rented'

            created_at = start_local - timedelta(minutes=random.randint(2, 15))
            Rental.objects.filter(pk=rental.pk).update(created_at=created_at)
