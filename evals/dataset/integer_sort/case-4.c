#include <stdio.h>
#include <stdlib.h>
static int cmp(const void*a,const void*b){long x=*(const long*)a,y=*(const long*)b;return (x>y)-(x<y);}

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
long values[64];size_t n=0;
while(n<64&&fscanf(f,"%ld",&values[n])==1)n++;
qsort(values,n?n-1:0,sizeof(long),cmp);
for(size_t i=0;i<n;i++)printf("%ld\n",values[i]);
fclose(f);return 0;
}
