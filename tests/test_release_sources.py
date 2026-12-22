import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import auto_builder
import sx_delivery


class ReleaseSourcesTest(unittest.TestCase):
    def test_missing_other_channel_package_preserves_archive_after_publication(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sx_delivery, "installed_version", return_value=None):
            directory = Path(tmp) / "updates"
            directory.mkdir()
            (directory / "LATEST.json").write_text('{"version":"0.2.4"}', encoding="utf-8")
            old = directory / "StreamXR_0.1.0_x64-setup.exe"
            old.write_bytes(b"archived package")
            build = Path(tmp) / "StreamXR_0.54.4_x64-setup.exe"
            build.write_bytes(b"new package")
            sx_delivery.publish_verified_release(directory, build, "0.54.4", scope="currentUser")
            current = json.loads((directory / "LATEST_USER.json").read_text(encoding="utf-8"))
            self.assertEqual((directory / current["file"]).read_bytes(), build.read_bytes())
            self.assertTrue(old.is_file())

    def test_setup_preserves_native_and_frontend_configuration(self):
        with tempfile.TemporaryDirectory() as root:
            front = Path(root) / "frontend"
            native = front / "src-tauri"
            native.mkdir(parents=True)
            (Path(root) / "VERSION").write_text("0.1.0", encoding="utf-8")
            (Path(root) / "CHANGELOG.md").write_text("## [0.1.0]\n", encoding="utf-8")
            bridge = Path(root) / "figma-bridge/code.js"
            bridge.parent.mkdir()
            bridge.write_text("const BRIDGE_RELEASE = '0.1.0';\n", encoding="utf-8")
            (native / "Cargo.lock").write_text('[[package]]\nname = "streamxr"\nversion = "0.1.0"\n', encoding="utf-8")
            (native / "build.rs").write_text("custom build rule", encoding="utf-8")
            (native / "Cargo.toml").write_text('[package]\nname = "streamxr"\nversion = "0.1.0"\n', encoding="utf-8")
            package = {"version": "0.1.0", "scripts": {"build": "vite build", "prebuild": "check design"}}
            (front / "package.json").write_text(json.dumps(package), encoding="utf-8")
            lock = {"version": "0.1.0", "packages": {"": {"version": "0.1.0"}}}
            (front / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
            config = {"version": "0.1.0", "app": {"windows": [{"decorations": False}]},
                      "bundle": {"resources": {"plugin.js": "plugins/plugin.js"},
                                 "windows": {"nsis": {"installMode": "currentUser", "installerIcon": "custom.ico"}}}}
            (native / "tauri.conf.json").write_text(json.dumps(config), encoding="utf-8")
            with patch.object(auto_builder, "FRONTEND_DIR", front), patch.object(auto_builder, "SRC_TAURI_DIR", native), \
                    patch.object(auto_builder, "log"), patch.dict("os.environ", {"STREAMXR_RELEASE_KIND": "patch", "STREAMXR_INSTALL_SCOPE": "currentUser"}):
                auto_builder.setup_tauri()
            actual = json.loads((native / "tauri.conf.json").read_text(encoding="utf-8"))
            self.assertEqual("0.1.0", actual["version"])
            self.assertEqual("const BRIDGE_RELEASE = '0.1.0';\n", bridge.read_text(encoding="utf-8"))
            self.assertIn('version = "0.1.0"', (native / "Cargo.lock").read_text(encoding="utf-8"))
            self.assertEqual(config["app"], actual["app"])
            self.assertEqual(config["bundle"]["resources"], actual["bundle"]["resources"])
            self.assertEqual("custom.ico", actual["bundle"]["windows"]["nsis"]["installerIcon"])
            self.assertEqual("custom build rule", (native / "build.rs").read_text(encoding="utf-8"))
            self.assertEqual(package["scripts"], json.loads((front / "package.json").read_text(encoding="utf-8"))["scripts"])
            self.assertEqual("0.1.0", json.loads((front / "package-lock.json").read_text(encoding="utf-8"))["packages"][""]["version"])
