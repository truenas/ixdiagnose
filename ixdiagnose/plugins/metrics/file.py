import copy
import os
import shutil
import tempfile
import time

from ixdiagnose.plugins.prerequisites.base import Prerequisite
from ixdiagnose.utils.command import Command
from typing import Callable, Dict, List, Tuple

from .base import Metric


class FileMetric(Metric):
    def __init__(
        self, name: str, file_path: str, prerequisites: List[Prerequisite] | None = None, extension: str = ".txt"
    ):
        """
        :param name: Name of the output file (not including the file extension).
        :param file_path: Path of the file to copy into the debug.
        :param prerequisites: List of `Prerequisite`s that must all evaluate to true before executing this `Metric`.
        :param extension: File extension to use for the output file.
        """
        super().__init__(name, prerequisites)
        self.extension: str = extension
        self.file_path: str = file_path

        assert type(self.file_path) is str and bool(self.file_path) is True

    @property
    def output_file_extension(self) -> str:
        return self.extension

    def execute_impl(self) -> Tuple[Dict, str]:
        report = {
            "error": None,
            "description": f"Contents of {self.file_path!r}",
        }
        output = ""
        try:
            shutil.copy(self.file_path, self.output_file_path(self.execution_context["output_dir"]))
        except FileNotFoundError:
            report["error"] = f"{self.file_path!r} file path does not exist"

        return report, output


class RedactedFileMetric(FileMetric):
    """
    Copies the specified text file, calling the redact_callback on each line
    to perform any necessary redaction.
    """

    def __init__(
        self,
        name: str,
        file_path: str,
        prerequisites: List[Prerequisite] = None,
        extension: str = ".txt",
        redact_callback: Callable[[str], str] | None = None,
    ):
        super().__init__(name, file_path, prerequisites, extension)
        self.redact_callback = redact_callback

    def execute_impl(self) -> Tuple[Dict, str]:
        return self.redacted_copy(self.file_path, f"Redacted contents of {self.file_path!r}"), ""

    def redacted_copy(self, src_path: str, description: str) -> Dict:
        """
        Copy `src_path` into the debug output, passing each line through `redact_callback`.
        """
        report = {
            "error": None,
            "description": description,
        }
        try:
            with open(src_path, "r", encoding="utf-8") as input_file:
                output_filepath = self.output_file_path(self.execution_context["output_dir"])
                with open(output_filepath, "w", encoding="utf-8") as output_file:
                    for line in input_file:
                        if self.redact_callback:
                            line = self.redact_callback(line)
                        output_file.write(line)
        except FileNotFoundError:
            report["error"] = f"{src_path!r} file path does not exist"

        return report


class CommandFileMetric(RedactedFileMetric):
    """
    Runs a command that writes its output to a file rather than stdout, then copies
    that file into the debug, calling the redact_callback on each line.

    The command is run with every occurrence of `OUTPUT_FILE` in its arguments replaced
    by the path of a file inside a private temporary directory, which is always removed
    afterwards.
    """

    OUTPUT_FILE = "{OUTPUT_FILE}"

    def __init__(
        self,
        name: str,
        cmd: Command,
        prerequisites: List[Prerequisite] | None = None,
        extension: str = ".txt",
        redact_callback: Callable[[str], str] | None = None,
    ):
        """
        :param name: Name of the output file (not including the file extension).
        :param cmd: `Command` to run; must reference `CommandFileMetric.OUTPUT_FILE` in its arguments.
        :param prerequisites: List of `Prerequisite`s that must all evaluate to true before executing this `Metric`.
        :param extension: File extension to use for the output file.
        :param redact_callback: Optional callback applied to each line of the command's output file.
        """
        # `file_path` is the name of the file the command writes, relative to the temporary directory.
        super().__init__(name, f"{name}{extension}", prerequisites, extension, redact_callback)
        self.cmd: Command = cmd

        assert isinstance(self.cmd, Command)
        if isinstance(self.cmd.command, str):
            assert self.OUTPUT_FILE in self.cmd.command
        else:
            assert any(self.OUTPUT_FILE in arg for arg in self.cmd.command)

    def command_for(self, output_path: str) -> Command:
        cmd = copy.copy(self.cmd)
        if isinstance(cmd.command, str):
            cmd.command = cmd.command.replace(self.OUTPUT_FILE, output_path)
        else:
            cmd.command = [arg.replace(self.OUTPUT_FILE, output_path) for arg in cmd.command]
        return cmd

    def execute_impl(self) -> Tuple[Dict, str]:
        with tempfile.TemporaryDirectory(prefix="ixdiagnose-") as tmpdir:
            output_path = os.path.join(tmpdir, self.file_path)
            cmd = self.command_for(output_path)
            start_time = time.time()
            cp = cmd.execute()
            if cp.returncode in cmd.safe_returncodes:
                report = self.redacted_copy(output_path, cmd.description)
            else:
                report = {
                    "error": cp.stderr or cp.stdout or f"Command returncode {cp.returncode!r} is not marked safe",
                    "description": cmd.description,
                }

        report.update(
            {
                "command": cmd.command,
                "execution_time": time.time() - start_time,
                "returncode": cp.returncode,
            }
        )
        return report, ""
