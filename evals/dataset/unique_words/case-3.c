#include <stdio.h>
#include <string.h>

int main(int argc,char **argv){
if(argc!=2)return 1;
FILE *f=fopen(argv[1],"rb");
if(!f)return 1;
char words[100][32],word[32];int n=0;
while(n<100&&fscanf(f,"%31s",word)==1){int duplicate=0;for(int i=0;i<n-1;i++)if(strcmp(words[i],word)==0)duplicate=1;
if(!duplicate){puts(word);strcpy(words[n++],word);}}
fclose(f);return 0;
}
