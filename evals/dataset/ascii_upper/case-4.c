#include <stdio.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
int c;
while((c=fgetc(f))!=EOF){if(c>='a'&&c<='z')c=c-('a'-'A');putchar(c);if(c=='\n')break;}
fclose(f);return 0;
}
