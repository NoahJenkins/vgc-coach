"""Run one Python script many times without starting an interpreter each time.

Usage: cli_fork_server.py SCRIPT

Each request is one JSON line on stdin: [arguments, stdout_path, stderr_path].
The reply is one line with the exit status, in subprocess.returncode form.

Only the script's top-level imports are loaded before the fork. Each run is its
own process, and it executes the whole script at the top level of that process,
so the interpreter itself handles exit statuses, tracebacks, and buffered output.
"""

import ast
import gc
import json
import os
import sys
import types


script_path = sys.argv[1]
with open(script_path, "rb") as handle:
    tree = ast.parse(handle.read(), script_path)
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        exec(compile(ast.Module([node], []), script_path, "exec"), {})
code = compile(tree, script_path, "exec")

# Keeps the garbage collector of each child from copying the shared pages.
gc.collect()
gc.freeze()

while True:
    request = sys.stdin.buffer.readline()
    if not request:
        sys.exit()
    child = os.fork()
    if child == 0:
        break
    status = os.waitpid(child, 0)[1]
    print(os.waitstatus_to_exitcode(status), flush=True)

# Only the child gets here.
arguments, stdout_path, stderr_path = json.loads(request)
for descriptor, path, flags in (
    (0, os.devnull, os.O_RDONLY),
    (1, stdout_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC),
    (2, stderr_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC),
):
    opened = os.open(path, flags, 0o600)
    os.dup2(opened, descriptor)
    os.close(opened)
sys.argv = [script_path, *arguments]
sys.path[0] = os.path.dirname(script_path)
script = types.ModuleType("__main__")
script.__file__ = script_path
sys.modules["__main__"] = script
exec(code, script.__dict__)
