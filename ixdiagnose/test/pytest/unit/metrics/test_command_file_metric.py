import filecmp
import os
import shutil
from subprocess import CompletedProcess

import pytest

from ixdiagnose.plugins.iscsi import redact_chap_passwords
from ixdiagnose.plugins.metrics.file import CommandFileMetric
from ixdiagnose.test.pytest.unit.utils import get_asset_path
from ixdiagnose.utils.command import Command


def scstadmin_cmd():
    return Command(
        ["scstadmin", "-noprompt", "-write_config", CommandFileMetric.OUTPUT_FILE],
        "SCST running config",
        serializable=False,
    )


def test_command_file_metric_redacts_and_cleans_up(mocker, tmp_path):
    raw_file_path = get_asset_path("redacted_file_metric_scst_input.txt")
    cooked_file_path = get_asset_path("redacted_file_metric_scst_output.txt")
    seen = {}

    def fake_execute(cmd):
        # The command writes its output to the substituted path, as scstadmin -write_config does.
        seen["command"] = cmd.command
        seen["output_path"] = cmd.command[-1]
        shutil.copy(raw_file_path, cmd.command[-1])
        return CompletedProcess(args=cmd.command, returncode=0, stdout="Writing ... done.\n", stderr="")

    mocker.patch("ixdiagnose.utils.command.Command.execute", autospec=True, side_effect=fake_execute)

    metric = CommandFileMetric(
        "scst_running", scstadmin_cmd(), extension=".conf", redact_callback=redact_chap_passwords
    )
    metric.execution_context = {"output_dir": str(tmp_path)}
    report, output = metric.execute_impl()

    assert output == ""
    assert report["error"] is None
    assert report["returncode"] == 0
    assert seen["command"][:3] == ["scstadmin", "-noprompt", "-write_config"]
    assert CommandFileMetric.OUTPUT_FILE not in seen["output_path"]
    # The template command must not have been modified.
    assert metric.cmd.command[-1] == CommandFileMetric.OUTPUT_FILE
    # The temporary directory the command wrote into is removed.
    assert not os.path.exists(os.path.dirname(seen["output_path"]))

    output_file_path = metric.output_file_path(str(tmp_path))
    assert output_file_path == os.path.join(str(tmp_path), "scst_running.conf")
    assert filecmp.cmp(cooked_file_path, output_file_path, False) is True


@pytest.mark.parametrize(
    "stdout,stderr,expected_error",
    [
        ("", "boom", "boom"),
        ("Failed to save configuration to file\n", "", "Failed to save configuration to file\n"),
        ("", "", "Command returncode 1 is not marked safe"),
    ],
)
def test_command_file_metric_command_failure(mocker, tmp_path, stdout, stderr, expected_error):
    mocker.patch(
        "ixdiagnose.utils.command.Command.execute",
        autospec=True,
        side_effect=lambda cmd: CompletedProcess(args=cmd.command, returncode=1, stdout=stdout, stderr=stderr),
    )

    metric = CommandFileMetric("scst_running", scstadmin_cmd(), extension=".conf")
    metric.execution_context = {"output_dir": str(tmp_path)}
    report, output = metric.execute_impl()

    assert output == ""
    assert report["error"] == expected_error
    assert report["returncode"] == 1
    assert not os.path.exists(metric.output_file_path(str(tmp_path)))


def test_command_file_metric_requires_output_file_placeholder():
    with pytest.raises(AssertionError):
        CommandFileMetric("bad", Command(["scstadmin", "-write_config", "/tmp/x"], "no placeholder"))
