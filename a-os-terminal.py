import ast
import datetime
import fnmatch
import getpass
import operator
import os
import platform
import random
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import time
import zipfile

from pathlib import Path


# ==========================================
# A-OS V3.1
# ==========================================

versi = "A-OS V4.0"
da = "Successfully ended system"

# Change to True to enable the access code.
REQUIRE_ACCESS_CODE = False

# Keep False when testing in an online editor.
ALLOW_HOST_COMMANDS = False

PARTITION_ROOT = Path.cwd()
ACTIVE_PARTITION = "a-os"

try:
    DEFAULT_USER = getpass.getuser()
except (KeyError, OSError):
    DEFAULT_USER = (
        os.environ.get("USER")
        or os.environ.get("USERNAME")
        or "user"
    )

if not re.fullmatch(r"[A-Za-z0-9_-]+", DEFAULT_USER):
    DEFAULT_USER = "user"

ACTIVE_USER = DEFAULT_USER


# ==========================================
# STARTUP SCREEN
# ==========================================

def startup():
    print("Welcome to A-OS!")
    print(versi)
    print("TERMINAL ==================")
    print("Say 'help' for help or 'programs' to see the programs.")

    sys.stdout.flush()


# ==========================================
# ACCESS CODE
# ==========================================

def make_access_code(minute):
    mixed = (minute * 2654435761) & 0xFFFFFFFF
    return "{:06d}".format(mixed % 1000000)


def authorize_terminal():
    if not REQUIRE_ACCESS_CODE:
        return True

    while True:
        try:
            entered_code = input("Access code: ").strip()

        except EOFError:
            print()
            print("This editor did not provide keyboard input.")
            return False

        current_minute = int(time.time() // 60)

        valid_codes = {
            make_access_code(current_minute + offset)
            for offset in (-1, 0, 1)
        }

        if entered_code in valid_codes:
            print("Access granted!")
            return True

        print("Incorrect or expired access code.")


# ==========================================
# FILE FUNCTIONS
# ==========================================

def path(value):
    return Path(value).expanduser()


def user_home(username):
    if username == DEFAULT_USER:
        return PARTITION_ROOT

    return PARTITION_ROOT / ".aos_users" / username


def format_bytes(size):
    units = ("B", "KB", "MB", "GB", "TB", "PB")

    size = float(size)

    for unit in units:
        if size < 1024 or unit == units[-1]:
            return "{:.1f} {}".format(size, unit)

        size /= 1024


def walk_files(root, include_hidden=False):
    for folder, directories, filenames in os.walk(root):

        directories[:] = sorted(
            name for name in directories
            if include_hidden or not name.startswith(".")
        )

        for filename in sorted(filenames):
            if include_hidden or not filename.startswith("."):
                yield Path(folder) / filename


def show_tree(root=".", prefix="", depth=0, max_depth=4):

    if depth >= max_depth:
        return

    try:
        entries = sorted(
            item for item in path(root).iterdir()
            if not item.name.startswith(".")
        )

    except OSError as error:
        print(error)
        return

    for index, item in enumerate(entries):

        last = index == len(entries) - 1

        connector = "└── " if last else "├── "

        print(prefix + connector + item.name)

        if item.is_dir() and not item.is_symlink():

            extension = "    " if last else "│   "

            show_tree(
                item,
                prefix + extension,
                depth + 1,
                max_depth
            )


def delete_file(filename, recursive=False):

    target = path(filename)

    if not target.exists() and not target.is_symlink():
        print("File not found:", target)
        return

    if target.resolve() in (
        PARTITION_ROOT.resolve(),
        Path.home().resolve(),
        Path(target.resolve().anchor)
    ):
        print("A-OS cannot delete this protected folder.")
        return

    print("You are about to delete:", target)
    print("Everything has consequences.")

    answer = input("Type yes to confirm: ").strip().lower()

    if answer != "yes":
        print("Deletion cancelled.")
        return

    if target.is_symlink():
        target.unlink()

    elif target.is_dir():

        if recursive:
            shutil.rmtree(target)
        else:
            target.rmdir()

    else:
        target.unlink()

    print("Deleted:", target)


# ==========================================
# CALCULATOR
# ==========================================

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
        ast.USub: operator.neg
    }

    def evaluate(node):

        if isinstance(node, ast.Expression):
            return evaluate(node.body)

        if isinstance(node, ast.Constant):

            if type(node.value) in (int, float):
                return node.value

            raise ValueError("Only numbers are allowed.")

        if isinstance(node, ast.BinOp):

            operation = type(node.op)

            if operation in operations:

                left = evaluate(node.left)
                right = evaluate(node.right)

                if operation == ast.Pow and abs(right) > 1000:
                    raise ValueError("Power is too large.")

                return operations[operation](left, right)

        if isinstance(node, ast.UnaryOp):

            operation = type(node.op)

            if operation in operations:
                return operations[operation](
                    evaluate(node.operand)
                )

        raise ValueError(
            "Use numbers and +, -, *, /, //, %, or **"
        )

    tree = ast.parse(expression, mode="eval")

    return evaluate(tree)


# ==========================================
# PYTHON EDITOR
# ==========================================

def edit_python(filename=None):

    code_lines = []

    if filename:

        filename = path(filename)

        if filename.is_file():

            code_lines = filename.read_text(
                encoding="utf-8"
            ).splitlines()

            print("Opened", filename)

        else:
            print("New Python file:", filename)

    print()
    print("================================")
    print("        A-OS PYTHON EDITOR")
    print("================================")
    print(":run     Run your Python code")
    print(":save    Save your Python code")
    print(":clear   Clear your code")
    print(":show    Show your code")
    print(":undo    Remove the last line")
    print(":help    Show commands")
    print(":quit    Return to A-OS")
    print()

    for number, line in enumerate(code_lines, 1):
        print("{:3} | {}".format(number, line))

    while True:

        try:
            line = input("... ")

        except EOFError:
            print("Editor closed.")
            return

        if line == ":run":

            source = "\n".join(code_lines)

            try:

                namespace = {
                    "__name__": "__main__",
                    "__file__": str(filename or "<pyrun>")
                }

                exec(
                    compile(
                        source,
                        str(filename or "<pyrun>"),
                        "exec"
                    ),
                    namespace
                )

            except Exception as error:
                print("Python error:", error)

            print("--- Editor ready ---")

        elif line == ":save" or line.startswith(":save "):

            try:

                parts = shlex.split(line)

                if len(parts) > 1:
                    filename = path(parts[1])

                if not filename:
                    print("Example: :save hello.py")
                    continue

                filename.parent.mkdir(
                    parents=True,
                    exist_ok=True
                )

                filename.write_text(
                    "\n".join(code_lines) + "\n",
                    encoding="utf-8"
                )

                print("Saved", filename)

            except (OSError, ValueError) as error:
                print("Save error:", error)

        elif line == ":clear":

            code_lines.clear()
            print("Code cleared.")

        elif line == ":show":

            for number, code in enumerate(code_lines, 1):
                print("{:3} | {}".format(number, code))

        elif line == ":undo":

            if code_lines:
                code_lines.pop()
                print("Last line removed.")

        elif line == ":help":

            print(":run")
            print(":save filename.py")
            print(":clear")
            print(":show")
            print(":undo")
            print(":quit")

        elif line == ":quit":

            print("Returning to A-OS.")
            return

        else:
            code_lines.append(line)


# ==========================================
# A-OS DESKTOP
# ==========================================

PROGRAMS = {
    "calc": "Calculate a maths expression",
    "tree": "Explore folders",
    "date": "Show the computer clock",
    "pyrun": "Write and run Python programs",
    "edit": "Edit Python files",
    "computer": "Show computer information",
    "snake": "Play Snake",
    "branch": "Browse files",
    "layout": "Open the A-OS desktop"
}


def open_layout():

    try:
        import tkinter as tk
        from tkinter import ttk

    except ImportError:

        print("Tkinter is unavailable.")
        print("Try running A-OS on your computer.")
        return

    try:
        window = tk.Tk()

    except tk.TclError as error:

        print("Desktop unavailable:", error)
        print("Your editor may not support windows.")
        return

    window.title("A-OS V3.1 Layout")
    window.geometry("800x500")
    window.configure(bg="#101827")

    root_folder = Path.cwd()

    title = tk.Label(
        window,
        text="A-OS V3.1",
        font=("Arial", 22, "bold"),
        foreground="#62f7be",
        background="#101827"
    )

    title.pack(pady=12)

    toolbar = ttk.Frame(window)
    toolbar.pack(fill="x", padx=10, pady=5)

    listing = ttk.Treeview(
        window,
        columns=("name", "type", "location"),
        show="headings"
    )

    listing.heading("name", text="Name")
    listing.heading("type", text="Type")
    listing.heading("location", text="Location / Description")

    listing.column("name", width=160)
    listing.column("type", width=100)
    listing.column("location", width=440)

    listing.pack(
        fill="both",
        expand=True,
        padx=10,
        pady=10
    )

    details = tk.Label(
        window,
        text="Welcome to A-OS!",
        background="#101827",
        foreground="white",
        anchor="w"
    )

    details.pack(fill="x", padx=10, pady=8)

    actions = {}

    def clear_listing():

        for item in listing.get_children():
            listing.delete(item)

        actions.clear()

    def add_item(name, kind, description, action=None):

        item = listing.insert(
            "",
            "end",
            values=(name, kind, str(description))
        )

        if action:
            actions[item] = action

    def show_home():

        clear_listing()

        add_item(
            "Programs",
            "Section",
            "Browse installed programs",
            show_programs
        )

        add_item(
            "Files",
            "Section",
            root_folder,
            lambda: show_folder(root_folder)
        )

        details.config(
            text="Double-click Programs or Files."
        )

    def show_programs():

        clear_listing()

        for name, description in PROGRAMS.items():

            add_item(
                name,
                "Program",
                description
            )

        details.config(
            text="Type a program name in the terminal to run it."
        )

    def show_folder(folder):

        clear_listing()

        folder = Path(folder)

        if folder != root_folder:

            add_item(
                "..",
                "Back",
                folder.parent,
                lambda: show_folder(folder.parent)
            )

        try:

            entries = sorted(
                folder.iterdir(),
                key=lambda item: (
                    not item.is_dir(),
                    item.name.lower()
                )
            )

            for entry in entries:

                if entry.name.startswith("."):
                    continue

                if entry.is_dir():

                    add_item(
                        entry.name,
                        "Folder",
                        entry,
                        lambda p=entry: show_folder(p)
                    )

                else:

                    add_item(
                        entry.name,
                        "File",
                        entry
                    )

            details.config(text=str(folder))

        except OSError as error:
            details.config(text=str(error))

    def double_click(event):

        item = listing.identify_row(event.y)

        if item in actions:
            actions[item]()

    def hover(event):

        item = listing.identify_row(event.y)

        if not item:
            return

        values = listing.item(item, "values")

        if not values:
            return

        name, kind, location = values

        if kind == "File":

            try:
                size = format_bytes(
                    Path(location).stat().st_size
                )

                details.config(
                    text="{} | {}".format(location, size)
                )

            except OSError:
                details.config(text=location)

        else:
            details.config(text=location)

    ttk.Button(
        toolbar,
        text="Home",
        command=show_home
    ).pack(side="left")

    ttk.Button(
        toolbar,
        text="Programs",
        command=show_programs
    ).pack(side="left")

    ttk.Button(
        toolbar,
        text="Files",
        command=lambda: show_folder(root_folder)
    ).pack(side="left")

    ttk.Button(
        toolbar,
        text="Close",
        command=window.destroy
    ).pack(side="right")

    listing.bind("<Double-1>", double_click)
    listing.bind("<Motion>", hover)

    show_home()

    window.mainloop()


# ==========================================
# SNAKE GAME
# ==========================================

def read_snake_move():

    prompt = "Move W/A/S/D or arrow keys. Q to quit: "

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

            key = {
                b"H": b"w",
                b"K": b"a",
                b"P": b"s",
                b"M": b"d"
            }.get(arrow, b"")

        print()

        return key.decode(
            "ascii",
            errors="ignore"
        ).lower()

    try:

        import select
        import termios
        import tty

        file_descriptor = sys.stdin.fileno()

        previous_settings = termios.tcgetattr(
            file_descriptor
        )

        try:

            tty.setraw(file_descriptor)

            key = os.read(file_descriptor, 1)

            if key == b"\x1b":

                sequence = b""

                for _ in range(2):

                    if select.select(
                        [file_descriptor],
                        [],
                        [],
                        0.1
                    )[0]:

                        sequence += os.read(
                            file_descriptor,
                            1
                        )

                key = {
                    b"[A": b"w",
                    b"[D": b"a",
                    b"[B": b"s",
                    b"[C": b"d"
                }.get(sequence, b"")

        finally:

            termios.tcsetattr(
                file_descriptor,
                termios.TCSADRAIN,
                previous_settings
            )

        print()

        if key in (b"\x03", b"\x04"):
            return None

        return key.decode(
            "ascii",
            errors="ignore"
        ).lower()

    except (ImportError, OSError, ValueError):

        try:
            return input().strip().lower()

        except EOFError:
            return None


def play_snake():

    width = 20
    height = 10

    snake = [
        (10, 5),
        (9, 5),
        (8, 5)
    ]

    directions = {
        "w": (0, -1),
        "a": (-1, 0),
        "s": (0, 1),
        "d": (1, 0)
    }

    direction = (1, 0)

    score = 0

    def place_food():

        empty = [
            (x, y)
            for x in range(width)
            for y in range(height)
            if (x, y) not in snake
        ]

        return random.choice(empty) if empty else None

    food = place_food()

    print()
    print("================================")
    print("          A-OS SNAKE")
    print("================================")
    print("O = Head")
    print("o = Body")
    print("* = Food")
    print("Q = Quit")

    while True:

        print()
        print("Score:", score)

        print("+" + "-" * width + "+")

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

            print("|" + "".join(row) + "|")

        print("+" + "-" * width + "+")

        move = read_snake_move()

        if move is None or move == "q":

            print("Game ended.")
            print("Final score:", score)
            return

        if move not in directions:

            print("Choose W, A, S, D or Q.")
            continue

        next_direction = directions[move]

        if next_direction == (
            -direction[0],
            -direction[1]
        ):

            print("You cannot turn back on yourself.")
            continue

        direction = next_direction

        head = (
            snake[0][0] + direction[0],
            snake[0][1] + direction[1]
        )

        eating = head == food

        if (
            head[0] < 0
            or head[0] >= width
            or head[1] < 0
            or head[1] >= height
            or head in (snake if eating else snake[:-1])
        ):

            print("GAME OVER!")
            print("Final score:", score)
            return

        snake.insert(0, head)

        if eating:

            score += 1
            food = place_food()

            if food is None:

                print("YOU WIN!")
                print("Final score:", score)
                return

        else:
            snake.pop()


# ==========================================
# FILE BROWSER
# ==========================================

def browse_branch():

    while True:

        files = {
            str(item.relative_to(Path.cwd())): item
            for item in walk_files(Path.cwd())
        }

        print()
        print("Files in", Path.cwd())

        for filename in files:
            print("  " + filename)

        if not files:

            print("No files found.")
            return

        selection = input(
            "Choose a filename or type back: "
        ).strip()

        if selection.lower() == "back":
            return

        if selection not in files:

            print("File not found.")
            continue

        target = files[selection]

        action = input(
            "Choose edit, delete, view or back: "
        ).strip().lower()

        if action == "edit":
            edit_python(target)

        elif action == "delete":
            delete_file(target)

        elif action == "view":
            print(target.read_text(encoding="utf-8"))


# ==========================================
# ARCHIVE MANAGEMENT
# ==========================================

def safe_extract(archive, destination):

    destination = path(destination).resolve()

    destination.mkdir(
        parents=True,
        exist_ok=True
    )

    if zipfile.is_zipfile(archive):

        with zipfile.ZipFile(archive) as bundle:

            for member in bundle.namelist():

                target = (
                    destination / member
                ).resolve()

                if os.path.commonpath(
                    [str(destination), str(target)]
                ) != str(destination):

                    raise ValueError(
                        "Unsafe archive path."
                    )

            bundle.extractall(destination)

    elif tarfile.is_tarfile(archive):

        if not hasattr(tarfile, "data_filter"):

            print("Upgrade Python to extract TAR files.")
            return

        with tarfile.open(archive, "r:*") as bundle:

            bundle.extractall(
                destination,
                filter="data"
            )

    else:
        raise ValueError("Unsupported archive format.")

    print("Extraction complete.")


def archive_command(args):

    if len(args) < 2:

        print("archive create file.zip folder")
        print("archive list file.zip")
        print("archive extract file.zip folder")
        return

    action = args[0]
    archive = path(args[1])

    if action == "create":

        if len(args) < 3:

            print("Choose files to archive.")
            return

        sources = [path(name) for name in args[2:]]

        for source in sources:

            if not source.exists():

                print("File not found:", source)
                return

            if source.resolve() == archive.resolve():

                print("Choose a different archive name.")
                return

        with zipfile.ZipFile(
            archive,
            "w",
            zipfile.ZIP_DEFLATED
        ) as bundle:

            for source in sources:

                if source.is_dir():

                    for filename in walk_files(
                        source,
                        include_hidden=True
                    ):

                        if filename.resolve() == archive.resolve():
                            continue

                        archive_name = (
                            Path(source.name)
                            / filename.relative_to(source)
                        )

                        bundle.write(
                            filename,
                            archive_name
                        )

                else:

                    bundle.write(
                        source,
                        source.name
                    )

        print("Created", archive)

    elif action == "list":

        if zipfile.is_zipfile(archive):

            with zipfile.ZipFile(archive) as bundle:

                for name in bundle.namelist():
                    print(name)

        elif tarfile.is_tarfile(archive):

            with tarfile.open(archive) as bundle:

                for name in bundle.getnames():
                    print(name)

        else:
            print("Unsupported archive format.")

    elif action == "extract":

        destination = (
            path(args[2])
            if len(args) > 2
            else Path.cwd()
        )

        safe_extract(archive, destination)

    else:
        print("Choose create, list or extract.")


# ==========================================
# USERS AND PARTITIONS
# ==========================================

def manage_user(command, args):

    global ACTIVE_USER
    global ACTIVE_PARTITION

    if command == "su":

        if len(args) != 1:

            print("Usage: su NAME")
            return

        args = ["switch", args[0]]

    if not args or args == ["list"]:

        users = {DEFAULT_USER}

        users_root = PARTITION_ROOT / ".aos_users"

        if users_root.is_dir():

            users.update(
                item.name
                for item in users_root.iterdir()
                if item.is_dir()
            )

        print("A-OS users:")

        for username in sorted(users):

            marker = (
                " (active)"
                if username == ACTIVE_USER
                else ""
            )

            print("  " + username + marker)

        return

    if len(args) != 2:

        print("user add NAME")
        print("user switch NAME")
        print("user list")
        return

    action, username = args

    if not re.fullmatch(
        r"[A-Za-z0-9_-]+",
        username
    ):

        print("Invalid username.")
        return

    home = user_home(username)

    if action == "add":

        if home.exists():

            print("User already exists.")
            return

        home.mkdir(parents=True)

        print("Created user:", username)

    elif action == "switch":

        if not home.is_dir():

            print("User does not exist.")
            return

        os.chdir(home)

        ACTIVE_USER = username
        ACTIVE_PARTITION = "a-os"

        print("Switched to user:", ACTIVE_USER)
        print("Home:", home)

    else:
        print("Choose add, switch or list.")


def manage_partition(args):

    global ACTIVE_PARTITION

    if len(args) != 2:

        print("partition add NAME")
        print("partition switch NAME")
        return

    action, name = args

    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):

        print("Invalid partition name.")
        return

    if name == "a-os":

        folder = PARTITION_ROOT

    else:

        folder = (
            PARTITION_ROOT
            / ".aos_partitions"
            / name
        )

    if action == "add":

        if name == "a-os":

            print("This partition already exists.")
            return

        folder.mkdir(
            parents=True,
            exist_ok=True
        )

        print("Partition ready:", name)

    elif action == "switch":

        if not folder.is_dir():

            print("Partition does not exist.")
            return

        os.chdir(folder)

        ACTIVE_PARTITION = name

        print("Switched to partition:", name)

    else:
        print("Choose add or switch.")


# ==========================================
# EMOJI PROGRAMS
# ==========================================

def happy_face():

    print("Here is a happy face to cheer you up!")
    print()

    rainbow = "🟥🟧🟨🟩🟦🟪🟥🟧🟨🟩🟦"

    rows = [
        ".........",
        "..o...o..",
        ".........",
        ".o.....o.",
        "..o...o..",
        "...o.o...",
        "....o....",
        "........."
    ]

    print(rainbow)

    for row in rows:

        row = row.replace(".", "🟨")
        row = row.replace("o", "⚫")

        print("🟦" + row + "🟪")

    print(rainbow)


def emoji_terminal():

    print("I am A-OS Terminal, made with Python!")
    print()

    rows = [
        "🟪🟪🟪🟪🟪🟪🟪🟪🟪🟪🟪🟪",
        "🟪⬛⬛⬛⬛⬛⬛⬛⬛⬛⬛🟪",
        "🟪⬛🟩🟩🟩⬛🟦🟦🟦⬛⬛🟪",
        "🟪⬛🟩⬛⬛⬛🟨🟨🟨⬛⬛🟪",
        "🟪⬛🟩🟩🟩⬛🟥🟥⬛⬛⬛🟪",
        "🟪⬛⬛⬛🟩⬛🟦🟦🟦⬛⬛🟪",
        "🟪⬛🟩🟩🟩⬛🟨🟨🟨⬛⬛🟪",
        "🟪⬛⬛⬛⬛⬛⬛⬛⬛⬛⬛🟪",
        "🟪🟪🟪🟪🟪🟪🟪🟪🟪🟪🟪🟪"
    ]

    for row in rows:
        print(row)

    print("🟩🟦🟨🟥 🟩🟦🟨🟥 🟩🟦🟨🟥")


# ==========================================
# HELP MENU
# ==========================================

def show_help():

    print("""
============================================
              A-OS COMMANDS
============================================

FILES

pwd                 Current folder
ls                  List files
ls -a               Include hidden files
cd NAME             Change folder
mkdir NAME          Create folder
touch FILE          Create file
new FILE.py         Create Python file
cat FILE            Read file
cp SOURCE DEST      Copy file
cp -r SOURCE DEST   Copy folder
mv SOURCE DEST      Move file
rm FILE             Delete file
rm -r FOLDER        Delete folder
delete              Delete using a prompt
tree                Display folder tree
branch              Browse files
find FOLDER NAME    Find files
stat FILE           File information
file FILE           Check file type

TEXT

head FILE           First ten lines
tail FILE           Last ten lines
less FILE           Read text
wc FILE             Count words
grep TEXT FILE      Search for text
sort FILE           Sort lines
uniq FILE           Remove repeated lines

SYSTEM

computer            Computer information
date                Current date and time
uname               Operating system
uptime              Computer uptime
ps                  Running processes
free                Memory information
df                  Disk space
du                  Folder size
logs                System logs
network             Network information
devtools            Development tools
which PROGRAM       Find a program

USERS

whoami              Current A-OS user
user list           List users
user add NAME       Create user
user switch NAME    Switch user
su NAME             Switch user
id                  User information
groups              User groups
chmod MODE FILE     Change permissions
chown USER FILE     Change ownership

STORAGE

partition add NAME
partition switch NAME
partition switch a-os

archive create FILE.zip FOLDER
archive list FILE.zip
archive extract FILE.zip FOLDER

PROGRAMS

programs            Installed programs
calc 12 * 8         Calculator
pyrun               Python editor
edit FILE.py        Edit Python file
snake               Play Snake
layout              Open desktop

FUN

omg                 Happy face
oh my god           Happy face
whoareyou           Emoji terminal
why                 About A-OS

OTHER

echo TEXT           Print text
clear               Clear screen
refresh             Refresh A-OS
version             Show version
help                Show commands
exit                Shut down A-OS

============================================
""")


# ==========================================
# TEXT COMMANDS
# ==========================================

def text_command(command, args):

    if not args:

        print("Please provide a filename.")
        return

    if command in ("grep", "search"):

        ignore_case = "-i" in args
        show_numbers = "-n" in args
        recursive = "-r" in args or "-R" in args

        values = [
            item for item in args
            if item not in ("-i", "-n", "-r", "-R")
        ]

        if len(values) < 2:

            print("Usage: grep TEXT FILE")
            return

        pattern = values[0]

        flags = re.IGNORECASE if ignore_case else 0

        matcher = re.compile(pattern, flags)

        files = []

        for filename in values[1:]:

            target = path(filename)

            if recursive and target.is_dir():
                files.extend(walk_files(target))
            else:
                files.append(target)

        for filename in files:

            try:

                with open(
                    filename,
                    "r",
                    encoding="utf-8"
                ) as file:

                    for number, line in enumerate(file, 1):

                        if matcher.search(line):

                            prefix = ""

                            if len(files) > 1:
                                prefix += str(filename) + ":"

                            if show_numbers:
                                prefix += str(number) + ":"

                            print(prefix + line.rstrip("\n"))

            except (OSError, UnicodeError) as error:
                print(error)

        return

    count = 10

    if command in ("head", "tail"):

        if args[0] == "-n" and len(args) >= 3:

            count = int(args[1])
            args = args[2:]

        elif re.fullmatch(r"-\d+", args[0]):

            count = int(args[0][1:])
            args = args[1:]

    if count < 0:

        print("Invalid line count.")
        return

    for filename in args:

        data = path(filename).read_text(
            encoding="utf-8"
        )

        lines = data.splitlines()

        if command == "head":
            lines = lines[:count]

        elif command == "tail":
            lines = lines[-count:] if count else []

        elif command == "sort":
            lines.sort()

        elif command == "uniq":

            lines = [
                line
                for index, line in enumerate(lines)
                if index == 0 or line != lines[index - 1]
            ]

        elif command == "wc":

            print("Lines:", len(lines))
            print("Words:", len(data.split()))
            print("Characters:", len(data))
            continue

        for line in lines:
            print(line)


# ==========================================
# SYSTEM INFORMATION
# ==========================================

def computer_info():

    print()
    print("================================")
    print("          A-OS COMPUTER")
    print("================================")
    print("OS:", versi)
    print("Python:", platform.python_version())
    print("Host OS:", platform.system())
    print("Processor:", platform.machine())
    print("Computer:", platform.node())
    print("Folder:", Path.cwd())
    print("User:", ACTIVE_USER)
    print("Partition:", ACTIVE_PARTITION)
    print("Programs:", ", ".join(PROGRAMS))
    print("================================")


def show_processes():

    proc = Path("/proc")

    if not proc.is_dir():

        print("Process listing unavailable.")
        return

    print("PID\tCOMMAND")

    processes = sorted(
        [
            item for item in proc.iterdir()
            if item.name.isdigit()
        ],
        key=lambda item: int(item.name)
    )

    for process in processes:

        try:

            name = (
                process / "comm"
            ).read_text().strip()

            print(process.name, name, sep="\t")

        except OSError:
            continue


def show_memory():

    try:

        memory = {}

        with open("/proc/meminfo", "r") as file:

            for line in file:

                parts = line.split()

                if len(parts) >= 2:

                    memory[
                        parts[0].rstrip(":")
                    ] = int(parts[1]) * 1024

        total = memory.get("MemTotal", 0)

        available = memory.get(
            "MemAvailable",
            memory.get("MemFree", 0)
        )

        print("Total:", format_bytes(total))
        print("Used:", format_bytes(total - available))
        print("Available:", format_bytes(available))

    except (OSError, ValueError):

        print("Memory information unavailable.")


def show_uptime():

    try:

        with open("/proc/uptime", "r") as file:

            seconds = int(
                float(file.read().split()[0])
            )

        days = seconds // 86400
        hours = (seconds % 86400) // 3600
        minutes = (seconds % 3600) // 60

        print(
            "Up",
            days,
            "days",
            hours,
            "hours",
            minutes,
            "minutes"
        )

    except (OSError, ValueError, IndexError):

        print("Uptime information unavailable.")


# ==========================================
# COMMAND PROCESSOR
# ==========================================

def run_builtin(command, args):

    if command == "help":

        show_help()

    elif command == "version":

        print(versi)

    elif command == "pwd":

        print(Path.cwd())

    elif command == "cd":

        if args:
            os.chdir(path(args[0]))
        else:
            os.chdir(Path.home())

    elif command == "ls":

        show_all = any(
            item in ("-a", "-la", "-al")
            for item in args
        )

        targets = [
            item for item in args
            if not item.startswith("-")
        ] or ["."]

        for target in targets:

            entries = sorted(
                os.listdir(path(target))
            )

            for entry in entries:

                if show_all or not entry.startswith("."):
                    print(entry)

    elif command == "mkdir":

        for item in args:

            if item == "-p":
                continue

            path(item).mkdir(
                parents=True,
                exist_ok="-p" in args
            )

            print("Created folder:", item)

    elif command == "touch":

        for item in args:

            path(item).touch()
            print("Created or updated:", item)

    elif command == "new":

        if not args:

            print("Usage: new FILE.py")
            return True

        filename = path(args[0])

        filename.touch()

        edit_python(filename)

    elif command in ("edit", "pyrun"):

        edit_python(
            args[0] if args else None
        )

    elif command in ("rm", "delete"):

        if not args:

            filename = input(
                "Location of file to delete: "
            ).strip()

            if not filename:

                print("No filename given.")
                return True

            args = [filename]

        recursive = any(
            flag in args
            for flag in ("-r", "-R", "-rf", "-fr")
        )

        for filename in args:

            if filename.startswith("-"):
                continue

            delete_file(filename, recursive)

    elif command == "cp":

        recursive = "-r" in args or "-R" in args

        items = [
            path(item) for item in args
            if item not in ("-r", "-R")
        ]

        if len(items) != 2:

            print("Usage: cp SOURCE DEST")
            return True

        source, destination = items

        if source.is_dir():

            if not recursive:

                print("Use cp -r to copy a folder.")
                return True

            shutil.copytree(
                source,
                destination,
                dirs_exist_ok=True
            )

        else:

            shutil.copy2(source, destination)

        print("Copied successfully.")

    elif command == "mv":

        if len(args) != 2:

            print("Usage: mv SOURCE DEST")
            return True

        shutil.move(
            str(path(args[0])),
            str(path(args[1]))
        )

        print("Moved successfully.")

    elif command in (
        "cat",
        "head",
        "tail",
        "less",
        "wc",
        "grep",
        "search",
        "sort",
        "uniq"
    ):

        text_command(command, args)

    elif command == "find":

        root = path(args[0]) if args else Path(".")

        pattern = args[1] if len(args) > 1 else "*"

        if root.is_file():

            if fnmatch.fnmatch(root.name, pattern):
                print(root)

        else:

            for filename in walk_files(root):

                if fnmatch.fnmatch(
                    filename.name,
                    pattern
                ):
                    print(filename)

    elif command == "stat":

        if not args:

            print("Usage: stat FILE")
            return True

        for item in args:

            target = path(item)
            info = target.stat()

            print("File:", target)
            print("Size:", info.st_size, "bytes")

            print(
                "Permissions:",
                oct(stat.S_IMODE(info.st_mode))
            )

            print(
                "Modified:",
                datetime.datetime.fromtimestamp(
                    info.st_mtime
                )
            )

    elif command == "file":

        for item in args:

            target = path(item)

            if target.is_dir():

                description = "Directory"

            elif zipfile.is_zipfile(target):

                description = "ZIP archive"

            elif tarfile.is_tarfile(target):

                description = "TAR archive"

            else:

                with open(target, "rb") as file:

                    data = file.read(2048)

                if not data:
                    description = "Empty file"

                elif b"\0" in data:
                    description = "Binary data"

                else:
                    description = "Text or unknown data"

            print(target, "-", description)

    elif command == "df":

        for item in args or ["."]:

            usage = shutil.disk_usage(path(item))

            print("Total:", format_bytes(usage.total))
            print("Used:", format_bytes(usage.used))
            print("Free:", format_bytes(usage.free))

    elif command == "du":

        for item in args or ["."]:

            target = path(item)

            if target.is_file():

                total = target.stat().st_size

            else:

                total = 0

                for filename in walk_files(
                    target,
                    include_hidden=True
                ):

                    try:
                        total += filename.stat().st_size

                    except OSError:
                        continue

            print(format_bytes(total), target)

    elif command in ("ps", "processes"):

        show_processes()

    elif command == "free":

        show_memory()

    elif command == "uptime":

        show_uptime()

    elif command == "uname":

        print(
            platform.system(),
            platform.node(),
            platform.release(),
            platform.machine()
        )

    elif command in ("logs", "journal"):

        candidates = (
            [path(args[0])]
            if args
            else [
                Path("/var/log/syslog"),
                Path("/var/log/messages")
            ]
        )

        found = False

        for target in candidates:

            if target.is_file():

                found = True

                print("---", target, "---")

                with open(
                    target,
                    "r",
                    encoding="utf-8",
                    errors="replace"
                ) as file:

                    for line in file.readlines()[-30:]:
                        print(line.rstrip())

                break

        if not found:
            print("No readable logs found.")

    elif command in ("id", "groups"):

        print("Computer user:", DEFAULT_USER)
        print("A-OS user:", ACTIVE_USER)

        try:

            import grp

            group_names = [
                grp.getgrgid(group).gr_name
                for group in os.getgroups()
            ]

            print("Groups:", ", ".join(group_names))

        except (
            ImportError,
            AttributeError,
            OSError,
            KeyError
        ):

            print("Group information unavailable.")

    elif command == "chmod":

        if len(args) != 2 or not re.fullmatch(
            r"[0-7]{3,4}",
            args[0]
        ):

            print("Usage: chmod MODE FILE")
            return True

        os.chmod(
            path(args[1]),
            int(args[0], 8)
        )

        print("Permissions changed.")

    elif command == "chown":

        if len(args) != 2:

            print("Usage: chown USER FILE")
            return True

        if not hasattr(shutil, "chown"):

            print("Ownership changes unavailable.")
            return True

        user, _, group = args[0].partition(":")

        shutil.chown(
            path(args[1]),
            user,
            group or None
        )

        print("Ownership changed.")

    elif command in ("network", "ip", "ifconfig"):

        print("Host:", socket.gethostname())

        if hasattr(socket, "if_nameindex"):

            interfaces = [
                name
                for number, name
                in socket.if_nameindex()
            ]

            print("Interfaces:", ", ".join(interfaces))

    elif command == "archive":

        archive_command(args)

    elif command == "apt":

        print("A-OS package installation unavailable.")
        print("Type devtools to see installed tools.")

    elif command in ("which", "devtools"):

        tools = (
            args
            if command == "which" and args
            else [
                "python",
                "python3",
                "git",
                "gcc",
                "clang",
                "make",
                "node",
                "javac"
            ]
        )

        for tool in tools:

            found = shutil.which(tool)

            print(
                tool,
                "-",
                found or "Not installed"
            )

    elif command == "echo":

        print(" ".join(args))

    elif command == "whoami":

        print(ACTIVE_USER)

    elif command in ("user", "su"):

        manage_user(command, args)

    elif command in ("partition", "partiton"):

        manage_partition(args)

    elif command == "branch":

        browse_branch()

    elif command == "snake":

        play_snake()

    elif command == "layout":

        open_layout()

    elif command == "why":

        print("A-OS is a lightweight terminal")
        print("environment built using Python.")
        print("It runs on your existing computer.")

    elif command == "programs":

        print("Installed programs:")
        print()

        for name, description in PROGRAMS.items():

            print(
                "{:14} {}".format(
                    name,
                    description
                )
            )

    elif command in ("computer", "thiscomputer"):

        computer_info()

    elif command == "omg" or (
        command == "oh"
        and args == ["my", "god"]
    ):

        happy_face()

    elif command == "whoareyou":

        emoji_terminal()

    elif command == "tree":

        root = args[0] if args else "."

        print(root)
        show_tree(root)

    elif command == "calc":

        if not args:

            print("Example: calc 12 * 8")
            return True

        expression = " ".join(args)

        result = calculate(expression)

        print(result)

    elif command == "date":

        print(
            datetime.datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        )

    elif command == "clear":

        print("\n" * 40)

    elif command == "refresh":

        print("\n" * 40)
        startup()

    elif command in ("exit", "shutdown"):

        print()
        print("Shutting down A-OS...")
        print(da)
        return False

    else:

        return None

    return True


# ==========================================
# MAIN TERMINAL
# ==========================================

def main():

    startup()

    if not authorize_terminal():
        return

    while True:

        try:

            if ACTIVE_PARTITION == "a-os":

                prompt_name = ACTIVE_USER

            else:

                prompt_name = ACTIVE_PARTITION

            prompt = "root@{}: $ ".format(
                prompt_name
            )

            line = input(prompt).strip()

            if not line:
                continue

            args = shlex.split(line)

            if not args:
                continue

            command = args[0].lower()

            arguments = args[1:]

            result = run_builtin(
                command,
                arguments
            )

            if result is False:
                break

            if result is None:

                if ALLOW_HOST_COMMANDS:

                    subprocess.run(
                        args,
                        check=False
                    )

                else:

                    print(
                        "Unknown command:",
                        command
                    )

                    print(
                        "Type help to see available commands."
                    )

        except EOFError:



            break

        except KeyboardInterrupt:

            print()
            print("Command cancelled.")

        except ZeroDivisionError:

            print("You cannot divide by zero.")

        except PermissionError:

            print("Permission denied.")

        except FileNotFoundError as error:

            print("File not found:", error)

        except UnicodeError as error:

            print("Text encoding error:", error)

        except Exception as error:

            print("A-OS error:", error)


# ==========================================
# START A-OS
# ==========================================

if __name__ == "__main__":
    main()
