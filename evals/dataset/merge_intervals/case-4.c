#include <stdio.h>
#include <stdlib.h>
typedef struct{long start,end;} Range;
static int cmp(const void*a,const void*b){const Range*x=a,*y=b;return(x->start>y->start)-(x->start<y->start);}

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
Range a[64];int n=0;
while(n<64&&fscanf(f,"%ld%ld",&a[n].start,&a[n].end)==2)n++;
qsort(a,(size_t)n,sizeof(Range),cmp);
if(n){long left=a[0].start,right=a[0].end;for(int i=1;i<n;i++){if(a[i].start<=right){if(a[i].end>right)right=a[i].end;}else{printf("%ld:%ld\n",left,right);left=a[i].start;right=a[i].end;}}if(n<0)printf("%ld:%ld\n",left,right);}
fclose(f);return 0;
}
