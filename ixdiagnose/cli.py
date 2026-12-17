import argparse
import os
import sys

from functools import partial
from ixdiagnose.event import event_callbacks
from typing import Callable, Collection, List, Optional

from .artifact import gather_artifacts
from .artifacts.factory import artifact_factory
from .config import conf, TIMEOUT_DEFAULT
from .plugin import generate_plugins_debug
from .plugins.factory import plugin_factory
from .run import generate_debug


text = ["Specified configuration for debug generation is "]


def name_list(values: str, known: Collection[str], reject_unknown: bool) -> List[str]:
    names = [value.strip() for value in values.split(",")]
    unknown = [name for name in names if name not in known]
    if unknown:
        message = f"Unknown names {unknown}. Choose from {', '.join(sorted(known))}"
        if reject_unknown:
            raise argparse.ArgumentTypeError(message)
        print(f"Warning: {message}", file=sys.stderr)

    return names


def positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("Value must be greater than 0")

    return number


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

    def callback(progress, desc):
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

    # A script can exclude a plugin that a later version removed, so an unknown name to exclude is not an error.
    excluded_artifacts = partial(name_list, known=artifact_factory.get_items(), reject_unknown=False)
    excluded_plugins = partial(name_list, known=plugin_factory.get_items(), reject_unknown=False)
    included_plugins = partial(name_list, known=plugin_factory.get_items(), reject_unknown=True)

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
            type=positive_int,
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
    command.add_argument("-Xa", "--exclude-artifacts", type=excluded_artifacts, help=exclude_artifacts_help)
    group = command.add_mutually_exclusive_group()
    group.add_argument("-Xp", "--exclude-plugins", type=excluded_plugins, help=exclude_plugins_help)
    group.add_argument("-Ip", "--include-plugins", type=included_plugins, help=include_plugins_help)

    command = add_command(artifact, "Gather artifacts")
    command.add_argument("-X", "--exclude", type=excluded_artifacts, help=exclude_artifacts_help)

    command = add_command(plugin, "Generate plugins' debug")
    group = command.add_mutually_exclusive_group()
    group.add_argument("-X", "--exclude", type=excluded_plugins, help=exclude_plugins_help)
    group.add_argument("-I", "--include", type=included_plugins, help=include_plugins_help)

    return parser


def main(args: Optional[List[str]] = None) -> None:
    options = vars(build_parser().parse_args(args))
    func = options.pop("func")
    try:
        func(**options)
    except KeyboardInterrupt:
        sys.exit("Aborted!")
