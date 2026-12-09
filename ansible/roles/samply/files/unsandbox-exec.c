/* wk's samply role builds this on a Mac as unsandbox-exec: `unsandbox-exec <library> <program> <args...>` execs the
 * program with the library ahead of whatever DYLD_INSERT_LIBRARIES holds. samply sets that variable to its own library
 * for the program it launches, over any value it is given, so the second library reaches MiniBrowser through this exec
 * (unsandbox.c says why). samply's library registers this process first and the program again after the exec, under
 * the same pid; the XPC copy of the variable is left as samply set it, so the web processes get samply's alone. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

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
    execv(argv[2], argv + 2);
    perror(argv[2]);
    return 127;
}
