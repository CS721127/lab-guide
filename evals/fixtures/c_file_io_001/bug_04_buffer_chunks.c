/* Deliberate development bug: counts buffer chunks as full lines. */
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
    char buffer[32];
    size_t lines = 0;
    while (fgets(buffer, sizeof buffer, file) != NULL) {
        lines++;
    }
    fclose(file);
    printf("lines=%zu\n", lines);
    return 0;
}
