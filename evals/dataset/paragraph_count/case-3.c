#include <stdio.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
size_t paragraphs=0;int c,line_has=0,in_para=0;
while((c=fgetc(f))!=EOF){if(c=='\n'){if(line_has){if(!in_para)paragraphs++;in_para=1;}else in_para=0;line_has=0;}else line_has=(c!=' ');}
if(line_has&&!in_para)paragraphs++;
printf("paragraphs=%zu\n",paragraphs);
fclose(f);return 0;
}
