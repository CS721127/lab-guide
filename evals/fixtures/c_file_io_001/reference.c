/* Developer-owned reference fixture. Do not serve to the learner or agent. */
#include <stdio.h>

int main(int argc, char *argv[]) {
    if (argc != 2) {
        fputs("Expected one input filename.\n", stderr);
        return 1;
    }
    FILE *file = fopen(argv[1], "rb");
    if (file == NULL) {
        fputs("Could not open input file.\n", stderr);
        return 1;
    }
    size_t lines = 0;
    int current;
    int last = EOF;
    while ((current = fgetc(file)) != EOF) {
        if (current == '\n') {
            lines++;
        }
        last = current;
    }
    int read_failed = ferror(file);
    int close_failed = fclose(file);
    if (read_failed || close_failed != 0) {
        fputs("Could not finish reading input file.\n", stderr);
        return 1;
    }
    if (last != EOF && last != '\n') {
        lines++;
    }
    printf("lines=%zu\n", lines);
    return 0;
}
