import pytest
import os
import sys

from types import SimpleNamespace

from ixdiagnose.cli import build_parser, main, progress_bar
from ixdiagnose.config import conf
from ixdiagnose.event import event_callbacks, send_event


@pytest.fixture
def cli(capsys):
    def invoke(args):
        exit_code = 0
        try:
            main(args)
        except SystemExit as e:
            exit_code = e.code
        return SimpleNamespace(exit_code=exit_code, output="".join(capsys.readouterr()))

    return invoke


@pytest.fixture(autouse=True)
def reset_config():
    conf.compress = False
    conf.compressed_path = None
    conf.clean_debug_path = False
    conf.debug_path = None
    conf.exclude_artifacts = []
    conf.exclude_plugins = []
    conf.include_plugins = []
    conf.structured_data = False
    conf.timeout = 20

    yield

    if conf.compress:
        os.remove(conf.compressed_path)


def test_plugin_with_required_args(cli):
    result = cli(["plugin", "--debug-path", "/tmp/debug"])
    assert result.exit_code == 0
    assert "Generated plugins' dump at /tmp/debug" in result.output


def test_plugin_without_debug_path(cli):
    result = cli(["plugin"])
    assert result.exit_code == 2
    assert "the following arguments are required: --debug-path" in result.output


def test_plugin_with_exclude_option(cli):
    result = cli(["plugin", "--debug-path", "/tmp/debug", "-X", "vm,network"])
    assert result.exit_code == 0
    assert "exclude plugins: ['vm', 'network']" in result.output
    assert "Generated plugins' dump at /tmp/debug" in result.output


def test_plugin_progressbar(cli):
    result = cli(["plugin", "--debug-path", "/tmp/debug"])
    assert result.exit_code == 0
    assert "Completed debug" in result.output


def test_artifact_with_required_args(cli):
    result = cli(["artifact", "--debug-path", "/tmp/debug"])
    assert result.exit_code == 0
    assert "Collected artifacts at /tmp/debug" in result.output


def test_artifact_without_debug_path(cli):
    result = cli(["artifact"])
    assert result.exit_code == 2
    assert "the following arguments are required: --debug-path" in result.output


def test_artifact_with_exclude_option(cli):
    result = cli(["artifact", "--debug-path", "/tmp/debug", "-X", "logs"])
    assert result.exit_code == 0
    assert "exclude artifacts: ['logs']" in result.output
    assert "Gathered artifact 'logs'" not in result.output
    assert "Collected artifacts at /tmp/debug" in result.output


def test_artifact_progressbar(cli):
    result = cli(["artifact", "--debug-path", "/tmp/debug"])
    assert result.exit_code == 0
    assert "Completed debug" in result.output


def test_artifact_with_no_exclude(cli):
    result = cli(["artifact", "--debug-path", "/tmp/debug", "-X"])
    assert result.exit_code == 2
    assert "argument -X/--exclude: expected one argument" in result.output


def test_run_with_serialized(cli):
    result = cli(["run", "-s"])
    assert result.exit_code == 0
    assert "generate debug in structured form." in result.output


def test_run_with_exclude_artifacts(cli):
    result = cli(["run", "-Xa", "logs,sys_info"])
    assert result.exit_code == 0
    assert "exclude artifacts: ['logs', 'sys_info']" in result.output


def test_run_command_custom_options(cli):
    result = cli(
        [
            "run",
            "-s",
            "-c",
            "/tmp/compress",
            "--debug-path",
            "/tmp/debug",
            "-t",
            "5",
            "-Xa",
            "logs,sys_info",
            "-Xp",
            "vm,network",
        ],
    )
    assert result.exit_code == 0
    assert "generate debug in structured form." in result.output
    assert "save debug as a compressed folder at: /tmp/compress" in result.output
    assert "timeout for debug generation: 5 seconds." in result.output
    assert "debug path set to /tmp/debug" in result.output
    assert "exclude artifacts: ['logs', 'sys_info']" in result.output
    assert "exclude plugins: ['vm', 'network']" in result.output


def test_path_validation(cli):
    result = cli(["run", "--debug-path", "tmp/debug"])
    result2 = cli(["run", "-c", "tmp/compress"])
    assert result.exit_code == 2
    assert result2.exit_code == 2
    assert "Path must be absolute" in result.output
    assert "Path must be absolute" in result2.output


def test_plugin_with_include_option(cli):
    result = cli(["plugin", "--debug-path", "/tmp/debug", "-I", "apps,system"])
    assert result.exit_code == 0
    assert "include plugins: ['apps', 'system']" in result.output
    assert "Generated plugins' dump at /tmp/debug" in result.output


def test_plugin_mutual_exclusion_include_exclude(cli):
    result = cli(["plugin", "--debug-path", "/tmp/debug", "-X", "vm", "-I", "apps"])
    assert result.exit_code == 2
    assert "argument -I/--include: not allowed with argument -X/--exclude" in result.output


def test_run_with_include_plugins(cli):
    result = cli(["run", "-Ip", "apps,system"])
    assert result.exit_code == 0
    assert "include plugins: ['apps', 'system']" in result.output


def test_run_mutual_exclusion_include_exclude_plugins(cli):
    result = cli(["run", "-Xp", "vm", "-Ip", "apps"])
    assert result.exit_code == 2
    assert "argument -Ip/--include-plugins: not allowed with argument -Xp/--exclude-plugins" in result.output


def test_run_include_plugins_with_other_options(cli):
    result = cli(["run", "-s", "--debug-path", "/tmp/debug", "-t", "5", "-Xa", "logs", "-Ip", "apps,system"])
    assert result.exit_code == 0
    assert "generate debug in structured form." in result.output
    assert "timeout for debug generation: 5 seconds." in result.output
    assert "debug path set to /tmp/debug" in result.output
    assert "exclude artifacts: ['logs']" in result.output
    assert "include plugins: ['apps', 'system']" in result.output


def test_plugin_with_no_include_argument(cli):
    result = cli(["plugin", "--debug-path", "/tmp/debug", "-I"])
    assert result.exit_code == 2
    assert "argument -I/--include: expected one argument" in result.output


def test_run_with_no_include_plugins_argument(cli):
    result = cli(["run", "-Ip"])
    assert result.exit_code == 2
    assert "argument -Ip/--include-plugins: expected one argument" in result.output


def test_run_with_existing_compress_path(cli, tmp_path):
    result = cli(["run", "-c", str(tmp_path)])
    assert result.exit_code == 2
    assert "Compressed path already exists" in result.output


@pytest.mark.parametrize(
    "args",
    [
        ["run", "-Ip", "cpu,nosuchname"],
        ["plugin", "--debug-path", "/tmp/debug", "-I", "nosuchname"],
    ],
)
def test_unknown_names_to_include(cli, args):
    result = cli(args)
    assert result.exit_code == 2
    assert "Unknown names ['nosuchname']. Choose from " in result.output


@pytest.mark.parametrize(
    "args,option",
    [
        (["run", "-Xa", "logs,nosuchname"], "exclude_artifacts"),
        (["run", "-Xp", "smb,nosuchname"], "exclude_plugins"),
        (["artifact", "--debug-path", "/tmp/debug", "-X", "logs,nosuchname"], "exclude"),
        (["plugin", "--debug-path", "/tmp/debug", "-X", "smb,nosuchname"], "exclude"),
    ],
)
def test_unknown_names_to_exclude(capsys, args, option):
    options = build_parser().parse_args(args)
    assert getattr(options, option) == args[-1].split(",")
    assert "Warning: Unknown names ['nosuchname']. Choose from " in capsys.readouterr().err


@pytest.mark.parametrize("timeout", ["0", "-5"])
def test_timeout_must_be_positive(cli, timeout):
    result = cli(["run", "-t", timeout])
    assert result.exit_code == 2
    assert "Value must be greater than 0" in result.output


def test_progress_bar_on_terminal(capsys, monkeypatch):
    def func():
        for progress, desc in ((0, "start"), (50, "half"), (100, "end")):
            send_event(progress, desc)
        return "/path"

    monkeypatch.setattr(event_callbacks, "CALLBACKS", [])
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert progress_bar(func) == "/path"
    assert capsys.readouterr().out == (
        f"\r\033[Kstart  [{'-' * 36}]    0%"
        f"\r\033[Khalf  [{'#' * 18}{'-' * 18}]   50%"
        f"\r\033[KCompleted debug  [{'#' * 36}]  100%\n"
    )
