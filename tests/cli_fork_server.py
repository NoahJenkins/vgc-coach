"""Run one Python script many times without starting an interpreter each time.

Usage: cli_fork_server.py SCRIPT REQUEST_FD REPLY_FD

Each request is one JSON line: the script's arguments. Each reply is one JSON
line: [exit status in subprocess.returncode form, stdout, stderr], with the bytes
of the two streams decoded as latin-1.

Only the script's top-level imports are loaded before the fork. Each run is its
own process, and it executes the whole script at the top level of that process,
so the interpreter itself handles exit statuses, tracebacks, and buffered output.
"""

import sys

loaded_at_startup = set(sys.modules)

import ast
import gc
import json
import os
import select
import types


def read_until_closed(descriptors):
    output = dict.fromkeys(descriptors, b"")
    still_open = list(descriptors)
    while still_open:
        for descriptor in select.select(still_open, [], [])[0]:
            chunk = os.read(descriptor, 65536)
            output[descriptor] += chunk
            if not chunk:
                still_open.remove(descriptor)
                os.close(descriptor)
    return [output[descriptor].decode("latin-1") for descriptor in descriptors]


script_path = sys.argv[1]
requests = open(int(sys.argv[2]), "rb")
replies = open(int(sys.argv[3]), "wb")
with open(script_path, "rb") as handle:
    tree = ast.parse(handle.read(), script_path)
code = compile(tree, script_path, "exec")

# From here on, imports resolve as they do for the script: its folder comes
# first, and no module that only this server needed is already loaded.
sys.path[0] = os.path.dirname(script_path)
for name in set(sys.modules) - loaded_at_startup:
    del sys.modules[name]
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        exec(compile(ast.Module([node], []), script_path, "exec"), {})

# Keeps the garbage collector of each child from copying the shared pages.
gc.collect()
gc.freeze()

while True:
    request = requests.readline()
    if not request:
        sys.exit()
    stdout_reader, stdout_writer = os.pipe()
    stderr_reader, stderr_writer = os.pipe()
    child = os.fork()
    if child == 0:
        break
    os.close(stdout_writer)
    os.close(stderr_writer)
    streams = read_until_closed([stdout_reader, stderr_reader])
    status = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
    replies.write(json.dumps([status, *streams]).encode() + b"\n")
    replies.flush()

# Only the child gets here.
os.dup2(stdout_writer, 1)
os.dup2(stderr_writer, 2)
for descriptor in (stdout_reader, stdout_writer, stderr_reader, stderr_writer):
    os.close(descriptor)
requests.close()
replies.close()
sys.argv = [script_path, *json.loads(request)]
script = types.ModuleType("__main__")
script.__file__ = script_path
sys.modules["__main__"] = script
exec(code, script.__dict__)
