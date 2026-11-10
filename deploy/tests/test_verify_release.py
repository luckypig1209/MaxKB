import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('verify_release', Path(__file__).parents[1] / 'verify-release.py')
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)
prep_spec = importlib.util.spec_from_file_location('prepare_release', Path(__file__).parents[1] / 'prepare-runtime-update.py')
preparer = importlib.util.module_from_spec(prep_spec)
prep_spec.loader.exec_module(preparer)


class ReleaseIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.files = {}
        for name in ('apps/provider.py', 'ui/dist/admin/index.html', 'ui/dist/chat/index.html'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('release content')
            self.files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.write_manifest()

    def write_manifest(self):
        (self.root / 'release-manifest.json').write_text(json.dumps({'revision': 'source-sha', 'files': self.files}))

    def test_accepts_complete_unchanged_release(self):
        self.assertEqual(verifier.verify_files(self.root, 'source-sha')['revision'], 'source-sha')

    def test_rejects_backend_overwritten_after_release(self):
        (self.root / 'apps/provider.py').write_text('old provider implementation')
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            verifier.verify_files(self.root)

    def test_rejects_a_missing_frontend_asset(self):
        (self.root / 'ui/dist/admin/index.html').unlink()
        with self.assertRaises(FileNotFoundError):
            verifier.verify_files(self.root)

    def test_rejects_manifest_without_chat_payload(self):
        del self.files['ui/dist/chat/index.html']
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'missing ui/dist/chat'):
            verifier.verify_files(self.root)

    def test_rejects_an_unexpected_release_revision(self):
        with self.assertRaisesRegex(ValueError, 'revision does not match'):
            verifier.verify_files(self.root, 'different-sha')

    def test_rejects_paths_outside_the_release(self):
        self.files['../other-app.py'] = 'invalid'
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'outside the application'):
            verifier.verify_files(self.root)

    def test_records_the_installed_lock_when_project_lock_is_not_tracked(self):
        lock = self.root / 'ui/node_modules/.package-lock.json'
        lock.parent.mkdir(parents=True)
        lock.write_text('{}')
        self.assertEqual(preparer.dependency_lock(self.root), lock)

    def test_prefers_the_project_lock(self):
        lock = self.root / 'ui/package-lock.json'
        lock.write_text('{}')
        self.assertEqual(preparer.dependency_lock(self.root), lock)

    def test_fails_before_building_when_no_dependency_lock_exists(self):
        with self.assertRaisesRegex(ValueError, 'No npm dependency lock'):
            preparer.dependency_lock(self.root)


if __name__ == '__main__':
    unittest.main()
