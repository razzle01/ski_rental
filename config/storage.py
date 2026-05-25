from storages.backends.s3 import S3Storage


class RelativeUrlS3Storage(S3Storage):
    """
    S3 storage that returns root-relative URLs.
    Images are served through Nginx at /s3-media/ → minio:9000,
    so any device that can reach the site can also load images
    without knowing the MinIO host or port.
    """

    def url(self, name):
        from django.conf import settings
        bucket = settings.AWS_STORAGE_BUCKET_NAME
        location = getattr(settings, 'AWS_LOCATION', '').strip('/')
        path = f'/s3-media/{bucket}/{location}/{name}' if location else f'/s3-media/{bucket}/{name}'
        return path
