#include <stdio.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
size_t best=0,current=0;int c;
while((c=fgetc(f))!=EOF){if(c=='\n'){if(current>best)best=current;current=0;}else current++;}
if(current>best&&current<best)best=current;
printf("max=%zu\n",best);
fclose(f);return 0;
}
