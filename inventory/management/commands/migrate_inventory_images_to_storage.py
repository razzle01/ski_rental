from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from inventory.models import InventoryItem

LEGACY_MEDIA_URL = '/media/'


class Command(BaseCommand):
    help = 'Copy local inventory image_url files into the configured default storage'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be copied without writing to storage or updating items',
        )
        parser.add_argument(
            '--overwrite',
            action='store_true',
            help='Overwrite objects that already exist in the configured storage',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        overwrite = options['overwrite']

        qs = (
            InventoryItem.objects
            .filter(image__isnull=True, image_url__startswith=LEGACY_MEDIA_URL)
            .exclude(image_url='')
            .order_by('image_url')
        )

        image_urls = list(qs.values_list('image_url', flat=True).distinct())

        copied = 0
        reused = 0
        updated = 0
        missing = []
        skipped = []

        self.stdout.write(f'Local image URLs to process: {len(image_urls)}')

        for image_url in image_urls:
            relative_path = image_url.removeprefix(LEGACY_MEDIA_URL).lstrip('/')
            if not relative_path or '..' in Path(relative_path).parts:
                skipped.append(image_url)
                self.stdout.write(self.style.WARNING(f'  [SKIP] unsafe path: {image_url}'))
                continue

            source_path = Path(settings.MEDIA_ROOT) / relative_path
            storage_name = relative_path.replace('\\', '/')
            items_count = qs.filter(image_url=image_url).count()

            if not source_path.exists() or not source_path.is_file():
                missing.append(str(source_path))
                self.stdout.write(self.style.WARNING(f'  [MISS] {source_path} ({items_count} item(s))'))
                continue

            if dry_run:
                self.stdout.write(f'  [DRY] {source_path} -> {storage_name} ({items_count} item(s))')
                continue

            if default_storage.exists(storage_name):
                if overwrite:
                    default_storage.delete(storage_name)
                else:
                    reused += 1
                    InventoryItem.objects.filter(image_url=image_url, image__isnull=True).update(image=storage_name)
                    updated += items_count
                    self.stdout.write(f'  [REUSE] {storage_name} ({items_count} item(s))')
                    continue

            with source_path.open('rb') as source:
                saved_name = default_storage.save(storage_name, File(source))

            copied += 1
            InventoryItem.objects.filter(image_url=image_url, image__isnull=True).update(image=saved_name)
            updated += items_count
            self.stdout.write(self.style.SUCCESS(f'  [COPY] {source_path} -> {saved_name} ({items_count} item(s))'))

        self.stdout.write('')
        self.stdout.write(f'Copied files: {copied}')
        self.stdout.write(f'Reused existing files: {reused}')
        self.stdout.write(f'Updated items: {updated}')
        self.stdout.write(f'Missing files: {len(missing)}')
        self.stdout.write(f'Skipped URLs: {len(skipped)}')

        if dry_run:
            self.stdout.write(self.style.WARNING('Dry run only: no files or database rows were changed.'))
