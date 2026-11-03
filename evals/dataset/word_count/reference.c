#include <stdio.h>
#include <ctype.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
size_t n=0;int c,in_word=0;
while((c=fgetc(f))!=EOF){int space=isspace((unsigned char)c);if(!space&&!in_word)n++;in_word=!space;}
printf("words=%zu\n",n);
fclose(f);return 0;
}
