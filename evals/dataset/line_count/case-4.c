#include <stdio.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
size_t n=0;int c,last='\n',any=0;
while((c=fgetc(f))!=EOF){if(c=='\n'&&last!='\n')n++;last=c;any=1;}
if(any&&last!='\n')n++;
printf("lines=%zu\n",n);
fclose(f);return 0;
}
