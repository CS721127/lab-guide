#include <stdio.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
char stack[1000]={0};int top=0,valid=1,c;
while((c=fgetc(f))!=EOF){if(c=='('||c=='['||c=='{'){if(top==1000){valid=0;break;}stack[top++]=(char)c;}
else if(c==')'||c==']'||c=='}'){if(top==0){valid=0;break;}char open=stack[--top];if((c==')'&&open!='(')||(c==']'&&open!='[')||(c=='}'&&open!='{')){valid=0;break;}}}
printf("balanced=%d\n",valid&&top==0);
fclose(f);return 0;
}
