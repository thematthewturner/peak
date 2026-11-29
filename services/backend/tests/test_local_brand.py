import builtins
import sys
from unittest.mock import Mock

from peak import local


def test_brand_mac_app_is_silent_without_appkit(monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "darwin")
    original_import = builtins.__import__

    def import_without_appkit(name, *args, **kwargs):
        if name == "AppKit":
            raise ImportError("AppKit unavailable")
        return original_import(name, *args, **kwargs)

    with monkeypatch.context() as patch:
        mock_import = Mock(side_effect=import_without_appkit)
        patch.setattr(builtins, "__import__", mock_import)
        local._brand_mac_app()

    assert any(call.args[0] == "AppKit" for call in mock_import.call_args_list)
    assert capsys.readouterr() == ("", "")


def test_brand_mac_app_sets_name_when_icons_are_missing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(local, "REPO", tmp_path)
    monkeypatch.setenv("PEAK_APP_BUNDLE", str(tmp_path / "Peak.app"))
    appkit = Mock()
    monkeypatch.setitem(sys.modules, "AppKit", appkit)

    local._brand_mac_app()

    appkit.NSProcessInfo.processInfo().setProcessName_.assert_called_once_with("Peak")
    bundle_info = appkit.NSBundle.mainBundle().infoDictionary()
    bundle_info.setObject_forKey_.assert_called_once_with("Peak", "CFBundleName")
    appkit.NSImage.alloc.assert_not_called()
    assert capsys.readouterr() == ("", "")



def test_a_failing_template_refresh_never_blocks_launch(monkeypatch, capsys):
    import importlib

    import peak.local as local

    materialize = importlib.import_module("peak.templates.materialize")

    def boom(db):
        raise RuntimeError("family bug")

    class FakeDb:
        rolled_back = committed = False

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    monkeypatch.setattr(materialize, "refresh_all", boom)
    db = FakeDb()
    assert local.refresh_templates(db) is False
    assert db.rolled_back and not db.committed
    assert "template refresh skipped (RuntimeError)" in capsys.readouterr().err
