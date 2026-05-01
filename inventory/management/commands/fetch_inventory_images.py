import time
import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from inventory.models import InventoryItem

KIND_SEARCH_LABELS = {
    'ski': 'alpine ski',
    'boots': 'ski boots',
    'poles': 'ski poles',
    'helmet': 'ski helmet',
    'goggles': 'ski goggles',
    'snowboard': 'snowboard',
    'snowboard_boots': 'snowboard boots',
}

DELAY = 5.0
RETRY_DELAY = 30.0
MAX_RETRIES = 3


def _safe_filename(kind, brand, model):
    name = f"{kind}_{brand}_{model}".replace(' ', '_').replace('/', '_')
    return name + '.jpg'


def _download(url, dest_path):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = resp.read()
    if len(data) < 2000:
        raise ValueError('Response too small, likely not an image')
    content_type = resp.headers.get('Content-Type', '')
    if 'html' in content_type:
        raise ValueError('Got HTML instead of image')
    with open(dest_path, 'wb') as f:
        f.write(data)


def _search_with_retry(ddgs, query, stderr_write):
    for attempt in range(MAX_RETRIES):
        try:
            results = list(ddgs.images(query, max_results=8))
            return results
        except Exception as e:
            if '403' in str(e) or 'Ratelimit' in str(e):
                wait = RETRY_DELAY * (attempt + 1)
                stderr_write(f'    Rate limited, waiting {int(wait)}s...')
                time.sleep(wait)
            else:
                raise
    return []


class Command(BaseCommand):
    help = 'Fetch product images for inventory items from the web'

    def add_arguments(self, parser):
        parser.add_argument('--overwrite', action='store_true', help='Overwrite already downloaded images')
        parser.add_argument('--dry-run', action='store_true', help='Show queries without downloading')
        parser.add_argument('--kind', help='Only process items of this kind (e.g. helmet, ski)')

    def handle(self, *args, **options):
        try:
            from ddgs import DDGS
        except ImportError:
            try:
                from duckduckgo_search import DDGS
            except ImportError:
                self.stderr.write(self.style.ERROR('Install ddgs: pip install ddgs'))
                return

        media_dir = Path(settings.MEDIA_ROOT) / 'inventory'
        media_dir.mkdir(parents=True, exist_ok=True)

        qs = InventoryItem.objects.order_by('kind', 'brand', 'model')
        if options['kind']:
            qs = qs.filter(kind=options['kind'])

        seen = set()
        unique_items = []
        for item in qs:
            key = (item.kind, item.brand, item.model)
            if key not in seen:
                seen.add(key)
                unique_items.append(item)

        self.stdout.write(f'Unique products to process: {len(unique_items)}\n')

        failed = []
        ddgs = DDGS()

        for item in unique_items:
            filename = _safe_filename(item.kind, item.brand, item.model)
            filepath = media_dir / filename
            local_url = f'/media/inventory/{filename}'

            if filepath.exists() and not options['overwrite']:
                self.stdout.write(f'  [SKIP] {item.brand} {item.model}')
                InventoryItem.objects.filter(
                    kind=item.kind, brand=item.brand, model=item.model,
                ).update(image_url=local_url)
                continue

            query = f'{item.brand} {item.model} {KIND_SEARCH_LABELS.get(item.kind, item.kind)}'
            self.stdout.write(f'  Searching: {query}')

            if options['dry_run']:
                continue

            try:
                results = _search_with_retry(ddgs, query, self.stderr.write)
                downloaded = False
                for result in results:
                    img_url = result.get('image', '')
                    if not img_url:
                        continue
                    try:
                        _download(img_url, filepath)
                        InventoryItem.objects.filter(
                            kind=item.kind, brand=item.brand, model=item.model,
                        ).update(image_url=local_url)
                        self.stdout.write(self.style.SUCCESS(f'    OK → {filename}'))
                        downloaded = True
                        break
                    except Exception:
                        continue

                if not downloaded:
                    self.stdout.write(self.style.WARNING(f'    FAILED: {item.brand} {item.model}'))
                    failed.append((item.kind, item.brand, item.model))

            except Exception as e:
                self.stdout.write(self.style.ERROR(f'    ERROR: {e}'))
                failed.append((item.kind, item.brand, item.model))

            time.sleep(DELAY)

        self.stdout.write(f'\nDone. Failed: {len(failed)}')
        if failed:
            self.stdout.write(self.style.WARNING('Items without image:'))
            for kind, brand, model in failed:
                self.stdout.write(f'  {brand} {model} ({kind})')
