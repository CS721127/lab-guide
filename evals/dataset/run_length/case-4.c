#include <stdio.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
int previous=EOF,c;size_t count=0;
while((c=fgetc(f))!=EOF&&c!='\n'){if(c==previous)count++;else{if(previous==EOF)printf("%c:%zu\n",previous,count);previous=c;count=1;}}
if(previous!=EOF)printf("%c:%zu\n",previous,count);
fclose(f);return 0;
}
