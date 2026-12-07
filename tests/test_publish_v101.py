"""Regression checks for persistent staging and copy-based publication."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.build_release_v10 import (
    APP_NAMES, REQUIRED_ASSETS, prepare_distribution, publish_bundle,
    validate_prepared_bundle, staged_bundle, check_destination,
)

class PublishTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo=Path(self.temp.name)
        self.stage=self.repo/"build/release_v10_fixture"
        self.bundle=self.stage/"dist/IoTMonitor"
        self.bundle.mkdir(parents=True)
        (self.bundle/"_internal").mkdir()
        (self.bundle/"_internal/runtime.dll").write_bytes(b"synthetic dependency")
        (self.bundle/"IoTMonitor.exe").write_bytes(b"synthetic executable")
        for name in REQUIRED_ASSETS:
            p=self.repo/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(b"synthetic public asset")
        prepare_distribution(self.bundle,self.repo,{"version":"test"})
        self.target=self.repo/"dist/IoT-Environmental-Monitoring-v1.0"

    def test_publish_preserves_staging_and_excludes_private_files(self):
        for name in ("runtime/private.db","runtime/app_v10.json",
                     "results/private.csv","data/raw/temperature.txt","broker/passwords"):
            p=self.bundle/name
            p.write_bytes(b"not for publication")
        check_destination(self.target)
        publish_bundle(self.bundle,self.target)
        validate_prepared_bundle(self.target)
        self.assertTrue((self.bundle/"_internal/runtime.dll").is_file())
        self.assertEqual((self.target/"_internal/runtime.dll").read_bytes(),b"synthetic dependency")
        self.assertFalse((self.target/"BUILD_INCOMPLETE.txt").exists())
        for name in ("runtime/private.db","runtime/app_v10.json",
                     "results/private.csv","data/raw/temperature.txt","broker/passwords"):
            self.assertFalse((self.target/name).exists())

    def test_existing_destination_not_overwritten(self):
        self.target.mkdir(parents=True)
        keep=self.target/"existing.db"
        keep.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            check_destination(self.target)
        with self.assertRaises(FileExistsError):
            publish_bundle(self.bundle,self.target)
        self.assertEqual(keep.read_bytes(),b"keep")

    def test_copy_failure_keeps_source_and_marks_destination(self):
        with patch("scripts.build_release_v10.shutil.copytree",side_effect=PermissionError("locked")):
            with self.assertRaises(PermissionError):
                publish_bundle(self.bundle,self.target)
        self.assertTrue((self.target/"BUILD_INCOMPLETE.txt").is_file())
        validate_prepared_bundle(self.bundle)
        with self.assertRaises(FileExistsError):
            publish_bundle(self.bundle,self.target)

    def test_tampered_executable_rejected_before_publication(self):
        (self.bundle/APP_NAMES[0]).write_bytes(b"corrupted")
        with self.assertRaises(ValueError):
            publish_bundle(self.bundle,self.target)
        self.assertFalse(self.target.exists())

    def test_missing_asset_rejected_before_publication(self):
        (self.bundle/"Readme.txt").unlink()
        with self.assertRaises(FileNotFoundError):
            publish_bundle(self.bundle,self.target)
        self.assertFalse(self.target.exists())

    def test_recover_only_local_build_stage(self):
        self.assertEqual(staged_bundle(self.stage,self.repo),self.bundle)
        with self.assertRaises(ValueError):
            staged_bundle(self.repo/"unrelated",self.repo)

    def test_publish_checks_shared_dependency_sizes(self):
        def bad_copy(src,dst):
            dst.mkdir()
            (dst/"runtime.dll").write_bytes(b"x")
        with patch("scripts.build_release_v10.shutil.copytree",side_effect=bad_copy):
            with self.assertRaises(OSError):
                publish_bundle(self.bundle,self.target)
        self.assertTrue((self.target/"BUILD_INCOMPLETE.txt").is_file())
        validate_prepared_bundle(self.bundle)

if __name__=="__main__":
    unittest.main()
