""" Memory shared by all the server processes.

The memory is allocated once by the main server process (see :func:`init`)
and is shared with:

- processes created with ``fork()`` (prefork workers), which inherit the
  mapping;
- processes created with ``fork()+exec()`` (gevent server), which lose their
  mappings on ``exec()``; the memory is therefore backed by a file descriptor
  which is passed to them (see :func:`pass_to_child`) and mapped again by
  :func:`init` in the new process.

A server reload (re-exec) does not pass it: the new server allocates a new
shared memory, the old workers keep using the old one until they stop.
"""
import contextlib
import mmap
import os
import tempfile
import threading

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

ENV_FD = 'ODOO_SHARED_MEMORY_FD'

__memory = None
""" The shared memory (``mmap.mmap``), ``None`` until :func:`init` is called. """
__fd = -1
""" File descriptor backing :data:`__memory`, ``-1`` if the mapping is anonymous. """
__thread_lock = threading.Lock()
""" Serializes the writers of the current process, see :func:`lock_write`. """

if hasattr(os, 'register_at_fork'):
    def __reset_thread_lock():
        # the lock may have been held by another thread at fork() time
        global __thread_lock  # noqa: PLW0603
        __thread_lock = threading.Lock()

    os.register_at_fork(after_in_child=__reset_thread_lock)


def init(size=1 << 25):
    """ Map the shared memory, inherited from the parent process when it was
    passed with :func:`pass_to_child`, or newly allocated otherwise. In the
    former case, the size of the inherited memory is used.
    """
    global __memory, __fd  # noqa: PLW0603
    if __memory is not None:
        raise RuntimeError("shared_memory already initialized")
    if inherited_fd := os.environ.pop(ENV_FD, None):
        __fd = int(inherited_fd)
        os.set_inheritable(__fd, False)
        size = os.fstat(__fd).st_size
    elif os.name != 'posix':
        # no fork nor exec of server processes, an anonymous mapping is enough
        __memory = mmap.mmap(-1, size)
        return
    elif hasattr(os, 'memfd_create'):
        __fd = os.memfd_create('odoo-shared-memory', os.MFD_CLOEXEC)
        os.ftruncate(__fd, size)
    else:
        # e.g. macOS: an unlinked temporary file
        __fd, path = tempfile.mkstemp(prefix='odoo-shared-memory-')
        os.unlink(path)
        os.ftruncate(__fd, size)
    __memory = mmap.mmap(__fd, size, mmap.MAP_SHARED)


def pass_to_child():
    """ Prepare the shared memory to be inherited by a process created with
    ``fork()+exec()``.

    :return: ``(env_update, pass_fds)``: the environment variables to add to
        the new process environment, and the file descriptors to keep open in
        it, suitable for ``subprocess.Popen(pass_fds=...)``; for
        ``os.execve``, make them inheritable with ``os.set_inheritable``.
    """
    if __fd < 0:
        return {}, ()
    return {ENV_FD: str(__fd)}, (__fd,)


@contextlib.contextmanager
def lock_write():
    """ Context manager holding an exclusive lock on the shared memory, and
    returning it (``mmap.mmap``), to write in it.

    The lock is made of a ``threading.Lock`` for the threads of the current
    process, and of a ``fcntl.lockf`` lock on the backing file for the other
    processes; the latter is owned by the process, hence the former. The lock
    is not reentrant.
    """
    if __memory is None:
        yield None
        return
    with __thread_lock:
        if __fd < 0 or fcntl is None:
            # anonymous mapping (Windows): no fork, hence no other process
            # shares it; on posix, anonymous mappings shared through fork()
            # would need another inter-process lock
            yield __memory
            return
        fcntl.lockf(__fd, fcntl.LOCK_EX)
        try:
            yield __memory
        finally:
            fcntl.lockf(__fd, fcntl.LOCK_UN)
