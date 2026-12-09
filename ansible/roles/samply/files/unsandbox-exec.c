/* wk's samply role builds this on a Mac as unsandbox-exec: `unsandbox-exec <library> <program> <args...>` runs the
 * program with the library ahead of whatever DYLD_INSERT_LIBRARIES holds, waits for it, and exits as it did. samply
 * sets that variable to its own library for the program it launches, over any value it is given, so the second library
 * reaches MiniBrowser through this (unsandbox.c says why). The XPC copy of the variable is left as samply set it, so
 * the web processes get samply's alone.
 *
 * It stays as the program's parent rather than exec'ing it: samply's root task is the first to register, this one,
 * and when it ended in an exec no registered task was alive until the program registered, which samply waits half a
 * second for before it ends the profile; a run through `wk samply` on tolken, 2026-12-09, recorded nothing that way.
 * A terminal's ctrl-C reaches the program from the terminal itself and is ignored here, as system(3) does; a SIGTERM
 * or SIGHUP sent to this process alone is passed on. */
#include <errno.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;
static pid_t child;

static void pass_on(int sig)
{
    if (child > 0)
        kill(child, sig);
}

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "usage: %s <library> <program> [<arg>...]\n", argv[0]);
        return 2;
    }
    const char *held = getenv("DYLD_INSERT_LIBRARIES");
    size_t size = strlen(argv[1]) + (held ? strlen(held) : 0) + 2;
    char *libraries = malloc(size);
    if (!libraries)
        return 1;
    snprintf(libraries, size, held && *held ? "%s:%s" : "%s", argv[1], held);
    setenv("DYLD_INSERT_LIBRARIES", libraries, 1);
    signal(SIGINT, SIG_IGN);
    signal(SIGQUIT, SIG_IGN);
    signal(SIGTERM, pass_on);
    signal(SIGHUP, pass_on);
    posix_spawnattr_t attr;
    posix_spawnattr_init(&attr);
    sigset_t defaults;
    sigemptyset(&defaults);
    sigaddset(&defaults, SIGINT);
    sigaddset(&defaults, SIGQUIT);
    posix_spawnattr_setsigdefault(&attr, &defaults);
    posix_spawnattr_setflags(&attr, POSIX_SPAWN_SETSIGDEF);
    int err = posix_spawn(&child, argv[2], NULL, &attr, argv + 2, environ);
    if (err) {
        fprintf(stderr, "%s: %s\n", argv[2], strerror(err));
        return 127;
    }
    int status;
    while (waitpid(child, &status, 0) < 0)
        if (errno != EINTR) {
            perror("waitpid");
            return 1;
        }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
