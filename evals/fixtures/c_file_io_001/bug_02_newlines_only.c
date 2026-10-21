/* Deliberate development bug: misses the final unterminated line. */
#include <stdio.h>

int main(int argc, char *argv[]) {
    if (argc != 2) {
        return 1;
    }
    FILE *file = fopen(argv[1], "rb");
    if (file == NULL) {
        fputs("Could not open input file.\n", stderr);
        return 1;
    }
    size_t lines = 0;
    int current;
    while ((current = fgetc(file)) != EOF) {
        if (current == '\n') {
            lines++;
        }
    }
    fclose(file);
    printf("lines=%zu\n", lines);
    return 0;
}
