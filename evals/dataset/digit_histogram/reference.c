#include <stdio.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
size_t count[10]={0};int c;
while((c=fgetc(f))!=EOF)if(c>='0'&&c<='9')count[c-'0']++;
for(int i=0;i<10;i++)printf("%d:%zu\n",i,count[i]);
fclose(f);return 0;
}
