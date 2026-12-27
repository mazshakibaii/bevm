// starter SECONDS EXE ARG...: run a program with our own input and output, and write its peak memory in kB and its forced switches as the
// last line of the error output. Linux starts the peak of a program at that of the process that starts it, so this one has to be small.
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    pid_t child = fork();
    if (child == 0) {
        alarm((unsigned)atoi(argv[1])); // It outlives the exec, so it ends the program itself.
        execv(argv[2], argv + 2);
        _exit(127);
    }
    int status;
    struct rusage used;
    if (child < 0 || wait4(child, &status, 0, &used) != child) return 2;
    fprintf(stderr, "\n%ld %ld", used.ru_maxrss, used.ru_nivcsw);
    return status != 0;
}
