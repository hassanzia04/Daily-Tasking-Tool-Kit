"""Where document files live: OCI Object Storage in production, local disk otherwise.

Configured the same way as the FFD Tracker app:
  OCI_NAMESPACE    object storage namespace — set this to switch OCI on
  OCI_BUCKET_NAME  private bucket (default transport-documents)
  OCI_REGION       e.g. me-dubai-1
Authentication is Instance Principals (the OCI compute instance's own identity
via a Dynamic Group + policy) — no access keys in .env.

With OCI_NAMESPACE empty (local/dev), files go to PRIVATE_MEDIA_ROOT on disk.
Either way files are never public: they only leave through the login-checked
download views.
"""
import logging
import mimetypes
import os

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, Storage
from django.utils.deconstruct import deconstructible

try:
    import oci as _oci
except ImportError:          # SDK not installed — OCI simply unavailable
    _oci = None

log = logging.getLogger(__name__)


def oci_enabled():
    return bool(settings.OCI_NAMESPACE)


class OCIStorageError(Exception):
    pass


_client_cache = None


def get_oci_client():
    """Object Storage client signed with Instance Principals (cached; retried on failure)."""
    global _client_cache
    if _client_cache is None:
        if _oci is None:
            raise OCIStorageError('OCI_NAMESPACE is set but the "oci" package is not installed.')
        try:
            signer = _oci.auth.signers.InstancePrincipalsSecurityTokenSigner()
            config = {'region': settings.OCI_REGION} if settings.OCI_REGION else {}
            _client_cache = _oci.object_storage.ObjectStorageClient(config=config, signer=signer)
        except Exception as exc:
            log.warning('OCI client could not be created (Instance Principals)', exc_info=True)
            raise OCIStorageError(f'Document storage (OCI) is unavailable: {exc}') from exc
    return _client_cache


def _is_not_found(exc):
    return _oci is not None and isinstance(exc, _oci.exceptions.ServiceError) and exc.status == 404


class OCIStorage(Storage):
    """Django storage backed by one private OCI bucket."""

    def _key(self, name):
        return f'{settings.OCI_OBJECT_PREFIX}{name}'.replace('\\', '/')

    def _call(self, method, **kwargs):
        return getattr(get_oci_client(), method)(
            namespace_name=settings.OCI_NAMESPACE, bucket_name=settings.OCI_BUCKET_NAME, **kwargs)

    def _save(self, name, content):
        if hasattr(content, 'seek'):
            content.seek(0)
        data = content.read()
        content_type = mimetypes.guess_type(name)[0] or 'application/octet-stream'
        self._call('put_object', object_name=self._key(name), put_object_body=data, content_type=content_type)
        return name

    def _open(self, name, mode='rb'):
        try:
            response = self._call('get_object', object_name=self._key(name))
        except Exception as exc:
            if _is_not_found(exc):
                raise FileNotFoundError(name) from exc
            raise
        return ContentFile(response.data.content, name=name)

    def delete(self, name):
        try:
            self._call('delete_object', object_name=self._key(name))
        except Exception as exc:
            if not _is_not_found(exc):
                log.warning('OCI delete failed for %s', name, exc_info=True)

    def exists(self, name):
        try:
            self._call('head_object', object_name=self._key(name))
            return True
        except Exception as exc:
            if _is_not_found(exc):
                return False
            raise

    def size(self, name):
        response = self._call('head_object', object_name=self._key(name))
        return int(response.headers.get('content-length', 0))

    def url(self, name):
        return None      # never public — served by the download views


@deconstructible
class PrivateStorage(Storage):
    """The storage every document FileField uses. Picks OCI or local disk on each
    call from settings, so switching needs no code or migration change."""

    def _backend(self):
        if oci_enabled():
            return OCIStorage()
        return FileSystemStorage(location=os.path.abspath(settings.PRIVATE_MEDIA_ROOT), base_url=None)

    def _save(self, name, content):
        return self._backend()._save(name, content)

    def _open(self, name, mode='rb'):
        return self._backend()._open(name, mode)

    def delete(self, name):
        return self._backend().delete(name)

    def exists(self, name):
        return self._backend().exists(name)

    def size(self, name):
        return self._backend().size(name)

    def url(self, name):
        return None

    def path(self, name):
        if oci_enabled():
            raise NotImplementedError('Files in OCI have no local path.')
        return self._backend().path(name)
