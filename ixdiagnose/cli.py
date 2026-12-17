import argparse
import os
import sys

from ixdiagnose.event import event_callbacks
from typing import Callable, List, Optional

from .artifact import gather_artifacts
from .config import conf, TIMEOUT_DEFAULT
from .plugin import generate_plugins_debug
from .run import generate_debug


text = ["Specified configuration for debug generation is "]


def list_type(values: str) -> List[str]:
    return [value.strip() for value in values.split(",")]


def update_configuration(
    timeout: int,
    compress: Optional[str] = None,
    debug_path: Optional[str] = None,
    excluded_artifacts: Optional[List[str]] = None,
    excluded_plugins: Optional[List[str]] = None,
    included_plugins: Optional[List[str]] = None,
) -> None:
    if compress:
        conf.compress = True
        conf.compressed_path = compress
        text.append(f"- save debug as a compressed folder at: {compress}")

    if timeout:
        conf.timeout = timeout
        text.append(f"- timeout for debug generation: {timeout} seconds.")

    if excluded_artifacts:
        conf.exclude_artifacts = excluded_artifacts
        text.append(f"- exclude artifacts: {excluded_artifacts}")

    if excluded_plugins:
        conf.exclude_plugins = excluded_plugins
        text.append(f"- exclude plugins: {excluded_plugins}")

    if included_plugins:
        conf.include_plugins = included_plugins
        text.append(f"- include plugins: {included_plugins}")

    if debug_path:
        conf.debug_path = debug_path
        text.append(f"- debug path set to {debug_path}")


def progress_bar(func: Callable) -> str:
    is_tty = sys.stdout.isatty()
    last_progress = 0

    def callback(progress, desc):
        nonlocal last_progress
        if progress < last_progress:
            # gather_artifacts ends with a progress value that is lower than the value before it.
            return

        last_progress = progress
        label = "Completed debug" if progress == 100 else desc
        if is_tty:
            filled = "#" * (progress * 36 // 100)
            print(f"\r\033[K{label}  [{filled:-<36}]  {progress:3}%", end="", flush=True)
        else:
            print(label, flush=True)

    event_callbacks.register(callback)
    try:
        return func()
    finally:
        if is_tty:
            print()


def absolute_path(value: str) -> str:
    if value and not os.path.isabs(value):
        raise argparse.ArgumentTypeError("Path must be absolute")

    return value


def new_absolute_path(value: str) -> str:
    if os.path.exists(absolute_path(value)):
        raise argparse.ArgumentTypeError("Compressed path already exists")

    return value


def run(
    serialized: bool,
    compress: str,
    debug_path: str,
    timeout: int,
    exclude_artifacts: List[str],
    exclude_plugins: List[str],
    include_plugins: List[str],
) -> None:
    if serialized:
        conf.structured_data = True
        text.append("- generate debug in structured form.")
    else:
        text.append("- generate debug in default non-structured form.")

    update_configuration(timeout, compress, debug_path, exclude_artifacts, exclude_plugins, include_plugins)

    print("\n".join(text))
    path = progress_bar(generate_debug)
    print(f"Debug saved at {path}")


def artifact(debug_path: str, timeout: int, exclude: List[str]) -> None:
    update_configuration(timeout, debug_path=debug_path, excluded_artifacts=exclude)

    print("\n".join(text))
    progress_bar(gather_artifacts)
    print(f"Collected artifacts at {debug_path}")


def plugin(debug_path: str, timeout: int, exclude: List[str], include: List[str]) -> None:
    update_configuration(timeout, debug_path=debug_path, excluded_plugins=exclude, included_plugins=include)

    print("\n".join(text))
    progress_bar(generate_plugins_debug)
    print(f"Generated plugins' dump at {debug_path}")


def build_parser() -> argparse.ArgumentParser:
    list_help = "A comma separated list without space or in quotes"
    exclude_artifacts_help = f"artifacts you want to exclude in debug (logs,sys_info). {list_help}"
    exclude_plugins_help = f"plugins you want to exclude in debug (smb,vm,network). {list_help}"
    include_plugins_help = f"plugins you want to include in debug (smb,vm,network). {list_help}"

    parser = argparse.ArgumentParser(allow_abbrev=False)
    commands = parser.add_subparsers(metavar="command", required=True)

    def add_command(func: Callable, description: str, debug_path_required: bool = True) -> argparse.ArgumentParser:
        command = commands.add_parser(func.__name__, help=description, description=description, allow_abbrev=False)
        command.set_defaults(func=func)
        command.add_argument(
            "--debug-path", type=absolute_path, required=debug_path_required, help="path where you want to save debug"
        )
        command.add_argument(
            "-t",
            "--timeout",
            type=int,
            default=TIMEOUT_DEFAULT,
            help="timeout value for middleware client in seconds (default: %(default)s)",
        )
        return command

    command = add_command(run, "Generate complete debug", debug_path_required=False)
    command.add_argument("-s", "--serialized", action="store_true", help="generate debug in structured form")
    command.add_argument(
        "-c",
        "--compress",
        type=new_absolute_path,
        help="get compressed debug, provide file name with complete path",
    )
    command.add_argument("-Xa", "--exclude-artifacts", type=list_type, help=exclude_artifacts_help)
    group = command.add_mutually_exclusive_group()
    group.add_argument("-Xp", "--exclude-plugins", type=list_type, help=exclude_plugins_help)
    group.add_argument("-Ip", "--include-plugins", type=list_type, help=include_plugins_help)

    command = add_command(artifact, "Gather artifacts")
    command.add_argument("-X", "--exclude", type=list_type, help=exclude_artifacts_help)

    command = add_command(plugin, "Generate plugins' debug")
    group = command.add_mutually_exclusive_group()
    group.add_argument("-X", "--exclude", type=list_type, help=exclude_plugins_help)
    group.add_argument("-I", "--include", type=list_type, help=include_plugins_help)

    return parser


def main(args: Optional[List[str]] = None) -> None:
    options = vars(build_parser().parse_args(args))
    func = options.pop("func")
    try:
        func(**options)
    except KeyboardInterrupt:
        sys.exit("Aborted!")
