import ast
import datetime
import getpass
import operator
import os
import random
import re
import shlex
import shutil
import stat
import subprocess
import sys


da = "Successfully ended system"
versi = "A-OS V4.1"
PARTITION_ROOT = os.path.abspath(os.getcwd())
AOS_BIN = os.path.join(PARTITION_ROOT, ".aos_bin")
os.makedirs(AOS_BIN, exist_ok=True)

os.environ["PATH"] = AOS_BIN + os.pathsep + os.environ.get("PATH", "")

ACTIVE_PARTITION = "a-os"
try:
    DEFAULT_USER = getpass.getuser()
except (KeyError, OSError):
    DEFAULT_USER = os.environ.get("USER") or os.environ.get("USERNAME") or "user"
if not re.match(r"^[A-Za-z0-9_-]+$", DEFAULT_USER):
    DEFAULT_USER = "user"
ACTIVE_USER = DEFAULT_USER


def user_home(username):
    if username == DEFAULT_USER:
        return PARTITION_ROOT
    return os.path.join(PARTITION_ROOT, ".aos_users", username)


def path(value):
    return os.path.expanduser(value)


def show_tree(root=".", prefix="", depth=0, max_depth=4):
    if depth >= max_depth:
        return
    try:
        entries = sorted(os.listdir(root))
    except OSError as error:
        print("{}: {}".format(root, error))
        return
    entries = [name for name in entries if not name.startswith(".")]
    for index, name in enumerate(entries):
        last = index == len(entries) - 1
        print("{}{}{}".format(prefix, "└── " if last else "├── ", name))
        full_path = os.path.join(root, name)
        if os.path.isdir(full_path) and not os.path.islink(full_path):
            show_tree(full_path, prefix + ("    " if last else "│   "), depth + 1, max_depth)


def calculate(expression):
    operations = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
        ast.UAdd: operator.pos,
        ast.USub: operator.neg,
    }

    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Num):
            return node.n
        if hasattr(ast, "Constant") and isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return node.value
            raise ValueError("only numbers are allowed")
        if isinstance(node, ast.BinOp) and type(node.op) in operations:
            return operations[type(node.op)](evaluate(node.left), evaluate(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in operations:
            return operations[type(node.op)](evaluate(node.operand))
        raise ValueError("use numbers and +, -, *, /, //, %, or **")

    return evaluate(ast.parse(expression, mode="eval"))


def edit_python(filename=None):
    code_lines = []
    if filename:
        filename = path(filename)
        if os.path.isfile(filename):
            with open(filename, "r") as file:
                code_lines = file.read().splitlines()
            print("Opened {}".format(filename))
        else:
            print("New Python file: {}".format(filename))

    print("Python editor.")
    print("Commands: :run, :save [file.py], :clear, :quit, :help")
    if code_lines:
        print("--- current code ---")
        for number, code_line in enumerate(code_lines, 1):
            print("{:>3} | {}".format(number, code_line))
        print("--- add or edit lines below; use :clear to start over ---")

    while True:
        try:
            if sys.stdin.isatty():
                line = input("... ")
            else:
                line = sys.stdin.readline()
                if not line:
                    return True
                line = line.rstrip("\r\n")
        except EOFError:
            return True

        if line == ":run":
            source = "\n".join(code_lines)
            try:
                namespace = {"__name__": "__main__", "__file__": filename or "<pyrun>"}
                exec(compile(source, filename or "<pyrun>", "exec"), namespace)
            except Exception as error:
                print("Python error: {}".format(error))
            print("--- editor ready ---")
        elif line.startswith(":save"):
            try:
                parts = shlex.split(line[1:])
                save_as = parts[1] if len(parts) > 1 else filename
                if not save_as:
                    print("Choose a filename: :save my_program.py")
                    continue
                filename = path(save_as)
                parent = os.path.dirname(filename)
                if parent and not os.path.isdir(parent):
                    os.makedirs(parent)
                with open(filename, "w") as file:
                    file.write("\n".join(code_lines))
                    if code_lines:
                        file.write("\n")
                print("Saved {}".format(filename))
            except (OSError, ValueError) as error:
                print("Save error: {}".format(error))
        elif line == ":clear":
            code_lines = []
            print("Code cleared.")
        elif line == ":help":
            print("Type Python code, then :run. Use :save [file.py] to save,")
            print(":clear to erase the editor, or :quit to leave.")
        elif line == ":quit":
            print(da)
            return True
        else:
            code_lines.append(line)


def read_snake_move():
    prompt = "Move (arrow keys or W/A/S/D, Q to quit): "
    if not sys.stdin.isatty():
        try:
            return input(prompt).strip().lower()
        except EOFError:
            return None

    print(prompt, end="", flush=True)
    if os.name == "nt":
        import msvcrt

        key = msvcrt.getch()
        if key in (b"\x00", b"\xe0"):
            arrow = msvcrt.getch()
            key = {b"H": b"w", b"K": b"a", b"P": b"s", b"M": b"d"}.get(arrow, b"")
        try:
            move = key.decode("ascii").lower()
        except UnicodeDecodeError:
            move = ""
        print()
        return move

    import select
    import termios
    import tty

    file_descriptor = sys.stdin.fileno()
    previous_settings = termios.tcgetattr(file_descriptor)
    try:
        tty.setraw(file_descriptor)
        key = sys.stdin.read(1)
        if key == "\x1b" and select.select([sys.stdin], [], [], 0.05)[0]:
            sequence = sys.stdin.read(2)
            key = {"[A": "w", "[D": "a", "[B": "s", "[C": "d"}.get(sequence, "")
    finally:
        termios.tcsetattr(file_descriptor, termios.TCSADRAIN, previous_settings)
    print()
    return key.lower()


def play_snake():
    """Play Snake using arrow keys or W/A/S/D, or Q to quit."""
    width = 20
    height = 10
    snake = [(width // 2, height // 2), (width // 2 - 1, height // 2), (width // 2 - 2, height // 2)]
    directions = {
        "w": (0, -1),
        "a": (-1, 0),
        "s": (0, 1),
        "d": (1, 0),
    }
    direction = (1, 0)
    score = 0

    def place_food():
        empty = [
            (x, y)
            for y in range(height)
            for x in range(width)
            if (x, y) not in snake
        ]
        return random.choice(empty) if empty else None

    food = place_food()
    print("Snake: use W/A/S/D then Enter to move, or Q to quit.")

    while True:
        print("Score: {}".format(score))
        for y in range(height):
            row = []
            for x in range(width):
                point = (x, y)
                if point == snake[0]:
                    row.append("O")
                elif point in snake:
                    row.append("o")
                elif point == food:
                    row.append("*")
                else:
                    row.append(".")
            print("".join(row))

        move = read_snake_move()
        if move is None or move == "q":
            print("Game ended. Final score: {}".format(score))
            return
        if move not in directions:
            print("Choose W, A, S, D, or Q.")
            continue

        next_direction = directions[move]
        if next_direction == (-direction[0], -direction[1]):
            print("The snake cannot turn back on itself.")
            continue
        direction = next_direction
        head = (snake[0][0] + direction[0], snake[0][1] + direction[1])
        eating = head == food
        if (head[0] < 0 or head[0] >= width or head[1] < 0 or head[1] >= height
                or head in (snake if eating else snake[:-1])):
            print("Game over! Final score: {}".format(score))
            return

        snake.insert(0, head)
        if eating:
            score += 1
            food = place_food()
            if food is None:
                print("You win! Final score: {}".format(score))
                return
        else:
            snake.pop()


def browse_branch():
    """Browse files under the current folder and choose an action for a file."""
    while True:
        files = []
        for folder, directories, filenames in os.walk(os.getcwd()):
            directories[:] = sorted(
                name for name in directories
                if not name.startswith(".")
            )
            for filename in sorted(filenames):
                if filename.startswith("."):
                    continue
                full_path = os.path.join(folder, filename)
                files.append(os.path.relpath(full_path, os.getcwd()))

        print("Files in {}:".format(os.getcwd()))
        if files:
            for filename in files:
                print("  {}".format(filename))
        else:
            print("  (no files found)")

        try:
            selection = input("{} [branch] filename or back: ".format(os.getcwd())).strip()
        except EOFError:
            return
        if selection.lower() == "back":
            return
        target = os.path.abspath(os.path.join(os.getcwd(), selection))
        if not os.path.isfile(target):
            print("File not found: {}".format(selection))
            continue

        while True:
            try:
                action = input("{} [edit/delete/back]: ".format(target)).strip().lower()
            except EOFError:
                return
            if action == "back":
                break
            if action == "edit":
                edit_python(target)
                break
            if action == "delete":
                try:
                    os.remove(target)
                    print("Deleted {}".format(target))
                except OSError as error:
                    print("Delete error: {}".format(error))
                break
            print("Choose edit, delete, or back.")


def execute_custom_command(cmd_path, args):
    """Run an executable script from .aos_bin or local path."""
    with open(cmd_path, "r", errors="replace") as f:
        first_line = f.readline().strip()

    if first_line.startswith("#!") and "python" in first_line:
        subprocess.call([sys.executable, cmd_path] + args)
    elif os.name == "nt":
        if cmd_path.endswith(".py"):
            subprocess.call([sys.executable, cmd_path] + args)
        else:
            subprocess.call([cmd_path] + args, shell=True)
    else:
        subprocess.call([cmd_path] + args)


def run_builtin(command, args):
    global ACTIVE_USER, ACTIVE_PARTITION
    if command == "delete":
        if not args:
            try:
                filename = input("Location of file to delete: ").strip()
            except EOFError:
                return True
            if not filename:
                print("No file location given.")
                return True
            args = [filename]
        command = "rm"
    if command == "pwd":
        print(os.getcwd())
    elif command == "cd":
        os.chdir(path(args[0]) if args else os.path.expanduser("~"))
    elif command == "ls":
        show_all = "-a" in args or "-la" in args or "-al" in args
        targets = [item for item in args if not item.startswith("-")] or ["."]
        for target in targets:
            entries = os.listdir(path(target))
            if not show_all:
                entries = [name for name in entries if not name.startswith(".")]
            if len(targets) > 1:
                print("{}:".format(target))
            print("  ".join(sorted(entries)))
    elif command == "mkdir":
        parents = "-p" in args
        for item in args:
            if not item.startswith("-"):
                os.makedirs(path(item), exist_ok=parents)
    elif command == "touch":
        for item in args:
            with open(path(item), "a"):
                os.utime(path(item), None)
    elif command == "chmod":
        if len(args) < 2:
            raise ValueError("usage: chmod +x FILE")
        mode_str, target = args[0], path(args[1])
        if "+x" in mode_str:
            current_mode = os.stat(target).st_mode
            os.chmod(target, current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        else:
            os.chmod(target, int(mode_str, 8))
    elif command == "install":
        if not args:
            raise ValueError("usage: install FILE")
        src = path(args[0])
        if not os.path.isfile(src):
            raise FileNotFoundError(src)
        dest = os.path.join(AOS_BIN, os.path.basename(src))
        shutil.move(src, dest)
        current_mode = os.stat(dest).st_mode
        os.chmod(dest, current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print("Installed '{}' as a command! Run it by typing: {}".format(os.path.basename(dest), os.path.basename(dest)))
    elif command == "new":
        if not args:
            raise ValueError("usage: new FILE.py")
        filename = path(args[0])
        with open(filename, "a"):
            pass
        edit_python(filename)
    elif command in ("pyrun", "edit"):
        edit_python(args[0] if args else None)
    elif command == "rm":
        recursive = "-r" in args or "-R" in args or "-rf" in args or "-fr" in args
        force = "-f" in args or "-rf" in args or "-fr" in args
        for item in args:
            if item.startswith("-"):
                continue
            target = path(item)
            absolute_target = os.path.abspath(target)
            is_protected_name = os.path.basename(absolute_target).lower() in ("root", "main", "main.py")
            is_aos_root = os.path.realpath(absolute_target) == os.path.realpath(PARTITION_ROOT)
            if is_protected_name or is_aos_root:
                try:
                    confirmation = input(
                        "This may delete '{}' . \n 1 Everything has consequences \n \n You might regret \n \n Do you still want to delete it?  \n Type yes to confirm: ".format(target)
                    ).strip().lower()
                except EOFError:
                    confirmation = ""
                if confirmation != "yes":
                    print("Deletion cancelled: {} was not removed.".format(target))
                    continue
            if os.path.isdir(target) and not os.path.islink(target):
                if recursive:
                    shutil.rmtree(target)
                else:
                    os.rmdir(target)
            elif os.path.exists(target) or os.path.islink(target):
                os.remove(target)
            elif not force:
                raise FileNotFoundError(item)
    elif command == "cp":
        recursive = "-r" in args or "-R" in args
        items = [path(item) for item in args if not item.startswith("-")]
        if len(items) != 2:
            raise ValueError("usage: cp [-r] SOURCE DEST")
        source, destination = items
        if os.path.isdir(source):
            if not recursive:
                raise ValueError("cp: omitting directory '{}' (use -r)".format(source))
            if sys.version_info >= (3, 8):
                shutil.copytree(source, destination, dirs_exist_ok=True)
            else:
                if os.path.exists(destination):
                    raise ValueError("destination already exists")
                shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)
    elif command == "mv":
        items = [path(item) for item in args if not item.startswith("-")]
        if len(items) != 2:
            raise ValueError("usage: mv SOURCE DEST")
        dest = items[1]
        if dest.rstrip("/") == "/usr/local/bin" and not os.access("/usr/local/bin", os.W_OK):
            dest = AOS_BIN
        shutil.move(items[0], dest)
    elif command == "cat":
        for item in args:
            with open(path(item), "r") as file:
                sys.stdout.write(file.read())
    elif command == "echo":
        print(" ".join(args))
    elif command == "whoami":
        print(ACTIVE_USER)
    elif command in ("user", "su"):
        if command == "su":
            if len(args) != 1:
                raise ValueError("usage: su NAME")
            action, username = "switch", args[0]
        elif not args or args[0] == "list":
            known_users = {DEFAULT_USER}
            users_root = os.path.join(PARTITION_ROOT, ".aos_users")
            try:
                known_users.update(
                    name for name in os.listdir(users_root)
                    if os.path.isdir(os.path.join(users_root, name))
                )
            except OSError:
                pass
            print("Users:")
            for username in sorted(known_users):
                marker = " (active)" if username == ACTIVE_USER else ""
                print("  {}{}".format(username, marker))
        elif len(args) == 2 and args[0] in ("add", "switch"):
            action, username = args
            if not re.match(r"^[A-Za-z0-9_-]+$", username):
                raise ValueError("user names may contain only letters, numbers, _ and -")
            home = user_home(username)
            if action == "add":
                if os.path.exists(home):
                    raise ValueError("user '{}' already exists".format(username))
                os.makedirs(home)
                print("Created user '{}' with home {}".format(username, home))
            else:
                if username != DEFAULT_USER and not os.path.isdir(home):
                    raise ValueError("user '{}' does not exist; use user add {}".format(username, username))
                os.chdir(home)
                ACTIVE_USER = username
                print("Switched to user '{}' (home: {})".format(username, home))
        else:
            raise ValueError("usage: user [list] | user add NAME | user switch NAME | su NAME")
    elif command == "branch":
        browse_branch()
    elif command == "snake":
        play_snake()
    elif command == "partition":
        if len(args) == 2 and args[0] == "add":
            name = args[1]
            if name == "a-os" or name in (".", "..") or os.path.basename(name) != name:
                raise ValueError("choose a simple partition name other than 'a-os'")
            partition_path = os.path.join(PARTITION_ROOT, ".aos_partitions", name)
            os.makedirs(partition_path, exist_ok=True)
            print("Partition '{}' is ready.".format(name))
        elif len(args) == 2 and args[0] == "switch":
            name = args[1]
            if name == "a-os":
                partition_path = PARTITION_ROOT
            else:
                partition_path = os.path.join(PARTITION_ROOT, ".aos_partitions", name)
            if not os.path.isdir(partition_path):
                raise ValueError("partition '{}' does not exist; use partition add {}".format(name, name))
            os.chdir(partition_path)
            ACTIVE_PARTITION = name
            print("Switched to partition '{}' ({})".format(name, os.getcwd()))
        else:
            raise ValueError("usage: partition add NAME | partition switch NAME")
    elif command == "why":
        print("A-OS is a simple layout on top of this terminal. This is not a linux terminal; it is a basic light-weitght a-os.")
    elif command == "help":
        print("A-OS computer commands:")
        print("  ls, cd, pwd, mkdir, new, touch, cat, cp, mv, rm, chmod, install, tree, branch")
        print("  pyrun [file.py], edit [file.py], programs, computer, calc, date")
        print("  user [list], user add NAME, user switch NAME, su NAME, whoami")
        print("  partition add NAME, partition switch NAME (default: a-os)")
        print("  snake, echo, clear, refresh, help, exit")
        print("Use quotes around file names or text that contains spaces.")
    elif command == "programs":
        custom_cmds = sorted(os.listdir(AOS_BIN))
        print("Installed programs:")
        print("  pyrun / edit  - write and run Python programs")
        print("  calc          - calculate a math expression")
        print("  tree          - explore folders")
        print("  date          - show the computer's clock")
        print("  computer      - show computer information")
        print("  snake         - play Snake (arrow keys or W/A/S/D, Q to quit)")
        if custom_cmds:
            print("Custom commands (.aos_bin):")
            for cmd in custom_cmds:
                print("  {}".format(cmd))
    elif command in ("computer", "thiscomputer"):
        print("A-OS Computer")
        print("OS: {}".format(versi))
        print("Python: {}.{}.{}".format(*sys.version_info[:3]))
        print("Folder: {}".format(os.getcwd()))
        print("User: {}".format(ACTIVE_USER))
        print("Partition: {}".format(ACTIVE_PARTITION))
        print("Programs: pyrun, calc, tree, date, branch")
    elif command == "tree":
        root = path(args[0]) if args else "."
        print(root)
        show_tree(root)
    elif command == "calc":
        if not args:
            raise ValueError("usage: calc EXPRESSION (example: calc 12 * 8)")
        print(calculate(" ".join(args)))
    elif command == "date":
        print(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    elif command == "clear":
        print("\n" * 40)
    elif command == "refresh":
        script = os.path.abspath(__file__)
        os.execv(sys.executable, [sys.executable, script] + sys.argv[1:])
    elif command == "exit":
        print(da)
        return False
    else:
        custom_path = os.path.join(AOS_BIN, command)
        if os.path.isfile(custom_path):
            execute_custom_command(custom_path, args)
            return True
        return None
    return True


def main():
    print("Welcome to A-OS!")
    print(versi)
    print("TERMINAL ==================")
    print("Say 'help' for help or 'programs' to see the programs.")

    while True:
        try:
            prompt_name = ACTIVE_USER if ACTIVE_PARTITION == "a-os" else ACTIVE_PARTITION
            line = input("root@{}: $ ".format(prompt_name))
        except EOFError:
            break
        if not line:
            continue
        args = []
        try:
            args = shlex.split(line)
            if not args:
                continue
            args[0] = args[0].lower()
            if args[0] == "partiton":
                args[0] = "partition"
            shell_syntax = any(symbol in line for symbol in ("|", ">", "<", ";", "&", "$", "`"))
            if shell_syntax:
                subprocess.call(line, shell=True)
                continue
            result = run_builtin(args[0], args[1:])
            if result is False:
                break
            if result is None:
                subprocess.call(line, shell=True)
        except (OSError, ValueError, SyntaxError) as error:
            print("{}: {}".format(args[0] if args else "error", error))


if __name__ == "__main__":
    main()
