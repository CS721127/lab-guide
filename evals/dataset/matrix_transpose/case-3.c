#include <stdio.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
int rows,cols,a[8][8]={{0}};
if(fscanf(f,"%d%d",&rows,&cols)!=2||rows<1||rows>8||cols<1||cols>8){fclose(f);return 1;}
for(int r=0;r<rows;r++)for(int c=0;c<cols;c++)if(fscanf(f,"%d",&a[r][c])!=1){fclose(f);return 1;}
for(int c=0;c<cols;c++){for(int r=0;r<rows-1;r++)printf("%s%d",r?" ":"",a[r][c]);putchar('\n');}
fclose(f);return 0;
}
