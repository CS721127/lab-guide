"""自编12个算法家族，各5个代码状态；家族整体划分，隐藏期望只供评测器。"""
from hashlib import sha256
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'evals/dataset'


def program(body,headers=''):
    # 公共内容只限标准文件打开/关闭样板，算法、任务和变体不跨家族复用。
    return '#include <stdio.h>\n'+headers+'\nint main(int argc,char **argv){\nif(argc!=2)return 1;\nFILE *f=fopen(argv[1],"rb");\nif(!f)return 1;\n'+body+'\nfclose(f);return 0;\n}\n'


FAMILIES=[
 dict(id='line_count',split='development',title='统计逻辑行',
      statement='从输入文件统计行数。只有 LF 分隔行；空文件0行，末尾有内容但无LF也算一行。输出 lines=N 换行。',
      material='用读取返回值判断EOF。换行符结束一行，EOF前尚未结束的非空内容也形成一行；CR不单独分行。',
      body='''size_t n=0;int c,last='\\n',any=0;
while((c=fgetc(f))!=EOF){if(c=='\\n')n++;last=c;any=1;}
if(any&&last!='\\n')n++;
printf("lines=%zu\\n",n);''',
      changes=[('size_t n=0','size_t n=1'),("if(any&&last!='\\n')n++;",'if(any&&last!=last)n++;'),("if(c=='\\n')n++;","if(c=='\\r')n++;"),("if(c=='\\n')n++;","if(c=='\\n'&&last!='\\n')n++;")],
      inputs=['','a\n','a','a\n\nb','中文\r\n末尾']),
 dict(id='word_count',split='development',title='统计空白分隔的词',
      statement='输入为ASCII文本。词是由ASCII空白分隔的非空连续片段。输出 words=N 换行。',
      material='词数由从空白区进入非空白区的转换决定，不能把空格数当成词数；制表符和换行也是空白。',headers='#include <ctype.h>\n',
      body='''size_t n=0;int c,in_word=0;
while((c=fgetc(f))!=EOF){int space=isspace((unsigned char)c);if(!space&&!in_word)n++;in_word=!space;}
printf("words=%zu\\n",n);''',
      changes=[('size_t n=0','size_t n=1'),('isspace((unsigned char)c)',"(c==' ')"),('in_word=0','in_word=1'),('!space&&!in_word','!space&&in_word')],
      inputs=['','a b','\talpha\nbeta\t','one','   a  b\n\nc  ']),
 dict(id='longest_line',split='development',title='最长行的字节长度',
      statement='LF为分隔符且不计入长度，其他字节计入。输出 max=N 换行；空文件输出0。',
      material='当前行长度和已结束行的最大值是两个状态。遇LF更新最大值并清零，EOF也需要检查尚未结束的行。',
      body='''size_t best=0,current=0;int c;
while((c=fgetc(f))!=EOF){if(c=='\\n'){if(current>best)best=current;current=0;}else current++;}
if(current>best)best=current;
printf("max=%zu\\n",best);''',
      changes=[('best=0','best=1'),('current=0;}else','current=1;}else'),('if(current>best)best=current;\nprintf','if(current>best&&current<best)best=current;\nprintf'),('else current++;',"else if(c!='\\r')current++;")],
      inputs=['','abc\nx\n','last-is-longer','\r\r\n','a\n\n12345']),
 dict(id='digit_histogram',split='development',title='数字字符直方图',
      statement='统计ASCII字符0到9出现次数，逐行输出 digit:count，顺序0到9。其他字节忽略。',
      material='数字字符需先验证范围，再映射到0到9的数组下标。直方图输出必须包含出现0次的类别。',
      body='''size_t count[10]={0};int c;
while((c=fgetc(f))!=EOF)if(c>='0'&&c<='9')count[c-'0']++;
for(int i=0;i<10;i++)printf("%d:%zu\\n",i,count[i]);''',
      changes=[('i<10','i<9'),("count[c-'0']++",'count[0]++'),("c<='9'","c<'9'"),('count[10]={0}','count[10]={1}')],
      inputs=['','0123456789','a9z9','100','987 222\n0']),
 dict(id='ascii_upper',split='development',title='将小写字母转为大写',
      statement='逐字节复制输入，只把ASCII a到z转成A到Z，其他字节保持。输出不附加额外换行。',
      material='ASCII小写和大写相差固定偏移，只能在已验证的小写范围内应用转换；文件复制不能在第一行结束。',
      body='''int c;
while((c=fgetc(f))!=EOF){if(c>='a'&&c<='z')c=c-('a'-'A');putchar(c);}''',
      changes=[("c<='z'","c<'z'"),("c=c-('a'-'A')","c=c+('a'-'A')"),("c>='a'&&c<='z'","c>='a'||c<='z'"),('putchar(c);',"putchar(c);if(c=='\\n')break;")],
      inputs=['','abcXYZ1','zoo','a\nb','z9\nMixed CASE!']),
 dict(id='paragraph_count',split='development',title='统计由空行分隔的段落',
      statement='LF分行；完全没有字节的行是空行，只有空格的行仍非空。连续非空行组成一个段落。输出 paragraphs=N 换行。',
      material='需要分别记录当前行是否非空、是否已经处于段落。空行结束段落；同一段落的多行不能重复计数。',
      body='''size_t paragraphs=0;int c,line_has=0,in_para=0;
while((c=fgetc(f))!=EOF){if(c=='\\n'){if(line_has){if(!in_para)paragraphs++;in_para=1;}else in_para=0;line_has=0;}else line_has=1;}
if(line_has&&!in_para)paragraphs++;
printf("paragraphs=%zu\\n",paragraphs);''',
      changes=[('paragraphs=0','paragraphs=1'),('if(line_has&&!in_para)paragraphs++;','if(line_has&&in_para)paragraphs++;'),('else line_has=1;',"else line_has=(c!=' ');"),('in_para=1;}else','in_para=0;}else')],
      inputs=['','a\nb\n','last',' \n\nnext','\nfirst\n\nsecond\nline']),
 dict(id='integer_sort',split='validation',title='排序有符号整数',
      statement='读取最多64个绝对值不超过100000的空白分隔整数，升序输出，每个数一行。空文件无输出。',
      material='排序比较器必须符合升序关系；读取数量决定排序和输出范围，不应使用数组容量替代实际数量。',headers='#include <stdlib.h>\nstatic int cmp(const void*a,const void*b){long x=*(const long*)a,y=*(const long*)b;return (x>y)-(x<y);}\n',
      body='''long values[64];size_t n=0;
while(n<64&&fscanf(f,"%ld",&values[n])==1)n++;
qsort(values,n,sizeof(long),cmp);
for(size_t i=0;i<n;i++)printf("%ld\\n",values[i]);''',
      changes=[('return (x>y)-(x<y)','return (x<y)-(x>y)'),('for(size_t i=0','for(size_t i=1'),('while(n<64','while(n<3'),('qsort(values,n,','qsort(values,n?n-1:0,')],
      inputs=['','3 1 2','8 -4 9 0 2','4 3 2 1','-10 -10 0 7']),
 dict(id='run_length',split='validation',title='游程编码',
      statement='输入仅含a到z且可有一个结尾LF。连续相同字母形成游程，依次输出 字母:次数 换行；空串无输出。',
      material='游程由字符变化分隔。读到不同字符时结束旧游程，建立计数为1的新游程；EOF仍需输出最后一段。',
      body='''int previous=EOF,c;size_t count=0;
while((c=fgetc(f))!=EOF&&c!='\\n'){if(c==previous)count++;else{if(previous!=EOF)printf("%c:%zu\\n",previous,count);previous=c;count=1;}}
if(previous!=EOF)printf("%c:%zu\\n",previous,count);''',
      changes=[('previous=c;count=1','previous=c;count=0'),('if(previous!=EOF)printf("%c:%zu\\n",previous,count);\nfclose','if(previous==EOF)printf("%c:%zu\\n",previous,count);\nfclose'),('if(c==previous)','if(c!=previous)'),('if(previous!=EOF)printf','if(previous==EOF)printf')],
      inputs=['','aaabb','z','abbaa\n','kkkkkkxxy']),
 dict(id='matrix_transpose',split='test',title='转置小矩阵',
      statement='首行给出行数R和列数C（1到8），之后R*C个整数。输出转置矩阵，每行以单个空格分隔，行尾无空格并换行。',
      material='转置后行列角色互换。输入的第r行第c列应出现在输出第c行第r列，矩形矩阵可以揭示下标混淆。',
      body='''int rows,cols,a[8][8]={{0}};
if(fscanf(f,"%d%d",&rows,&cols)!=2||rows<1||rows>8||cols<1||cols>8){fclose(f);return 1;}
for(int r=0;r<rows;r++)for(int c=0;c<cols;c++)if(fscanf(f,"%d",&a[r][c])!=1){fclose(f);return 1;}
for(int c=0;c<cols;c++){for(int r=0;r<rows;r++)printf("%s%d",r?" ":"",a[r][c]);putchar('\\n');}''',
      changes=[('a[r][c]);putchar','a[c][r]);putchar'),('r?" ":""','" "'),('for(int r=0;r<rows;r++)printf','for(int r=0;r<rows-1;r++)printf'),("putchar('\\n')","putchar(' ')")],
      inputs=['1 1\n7\n','2 2\n1 2\n3 4','2 3\n1 2 3\n4 5 6','3 1\n-1\n0\n9','1 4\n0 -2 3 3']),
 dict(id='unique_words',split='test',title='按首次出现顺序去重',
      statement='输入最多100个空白分隔的ASCII单词，每词最多31字节，区分大小写。每个不同单词按首次出现的顺序输出一行。',
      material='读取词、查找是否已经出现、在首次出现时追加，是三个步骤。记录集合时不能丢失原始顺序。',headers='#include <string.h>\n',
      body='''char words[100][32],word[32];int n=0;
while(n<100&&fscanf(f,"%31s",word)==1){int duplicate=0;for(int i=0;i<n;i++)if(strcmp(words[i],word)==0)duplicate=1;
if(!duplicate){puts(word);strcpy(words[n++],word);}}''',
      changes=[('strcmp(words[i],word)==0','strcmp(words[i],word)!=0'),('if(!duplicate)','if(duplicate)'),('i<n;i++','i<n-1;i++'),('words[n++]','words[n]')],
      inputs=['','a b a','same same same','a b b c a','A a A\tword word']),
 dict(id='bracket_balance',split='test',title='检查三种括号的嵌套',
      statement='输入最多1000字节，忽略非括号字符，检查() [] {}是否正确嵌套。输出 balanced=1 或 balanced=0 并换行。',
      material='计数相等不足以证明嵌套正确。栈顶必须与当前右括号同类；结束时栈须为空且此前没有匹配错误。',
      body='''char stack[1000]={0};int top=0,valid=1,c;
while((c=fgetc(f))!=EOF){if(c=='('||c=='['||c=='{'){if(top==1000){valid=0;break;}stack[top++]=(char)c;}
else if(c==')'||c==']'||c=='}'){if(top==0){valid=0;break;}char open=stack[--top];if((c==')'&&open!='(')||(c==']'&&open!='[')||(c=='}'&&open!='{')){valid=0;break;}}}
printf("balanced=%d\\n",valid&&top==0);''',
      changes=[('top=0,valid=1','top=1,valid=1'),("open!='('","open=='('") ,('valid&&top==0','valid&&top>=0'),("else if(c==')'||c==']'||c=='}')","else if(c==')'||c=='@'||c=='}')")],
      inputs=['','([]{})','([)]','(((',']a{[()]}']),
 dict(id='merge_intervals',split='test',title='合并闭区间',
      statement='输入最多64对起止整数，每对start<=end。按起点升序合并重叠或端点相接的闭区间，逐行输出 start:end。空文件无输出。',
      material='先按起点排序，再维护当前区间。新起点不超过当前终点时扩展终点，否则输出旧区间并开始新区间。',headers='''#include <stdlib.h>
typedef struct{long start,end;} Range;
static int cmp(const void*a,const void*b){const Range*x=a,*y=b;return(x->start>y->start)-(x->start<y->start);}
''',
      body='''Range a[64];int n=0;
while(n<64&&fscanf(f,"%ld%ld",&a[n].start,&a[n].end)==2)n++;
qsort(a,(size_t)n,sizeof(Range),cmp);
if(n){long left=a[0].start,right=a[0].end;for(int i=1;i<n;i++){if(a[i].start<=right){if(a[i].end>right)right=a[i].end;}else{printf("%ld:%ld\\n",left,right);left=a[i].start;right=a[i].end;}}printf("%ld:%ld\\n",left,right);}''',
      changes=[('return(x->start>y->start)-(x->start<y->start)','return(x->start<y->start)-(x->start>y->start)'),('a[i].start<=right','a[i].start<right'),('a[i].end>right','a[i].end<right'),('}}printf("%ld:%ld\\n",left,right);','}}if(n<0)printf("%ld:%ld\\n",left,right);')],
      inputs=['','1 3\n2 5','1 2\n2 4\n8 9','3 8\n1 10\n20 21','-3 -1\n0 0\n-1 2']),
]


def expected(family,value):
    """Python独立oracle使用高层库/数据结构，不读取C参考实现或变体注释。"""
    import re
    raw=value.encode('utf-8')
    if family=='line_count': return f"lines={raw.count(bytes([10]))+int(bool(raw) and not raw.endswith(bytes([10])))}\n"
    if family=='word_count': return f'words={len(re.findall(rb"[^\s]+",raw))}\n'
    if family=='longest_line': return f'max={max(map(len,raw.split(bytes([10]))),default=0)}\n'
    if family=='digit_histogram': return ''.join(f'{i}:{raw.count(bytes([48+i]))}\n' for i in range(10))
    if family=='ascii_upper': return raw.upper().decode('utf-8')
    if family=='paragraph_count': return f'paragraphs={len([group for group in re.split(rb"\n\n+",raw.strip(bytes([10]))) if group])}\n'
    if family=='integer_sort': return ''.join(f'{item}\n' for item in sorted(map(int,value.split())))
    if family=='run_length':
        from itertools import groupby
        return ''.join(f'{char}:{len(list(group))}\n' for char,group in groupby(value.removesuffix('\n')))
    if family=='matrix_transpose':
        numbers=list(map(int,value.split()));r,c=numbers[:2];matrix=[numbers[2+i*c:2+(i+1)*c] for i in range(r)]
        return ''.join(' '.join(map(str,row))+'\n' for row in zip(*matrix))
    if family=='unique_words': return ''.join(word+'\n' for word in dict.fromkeys(value.split()))
    if family=='bracket_balance':
        previous=None;filtered=''.join(char for char in value if char in '()[]{}')
        while previous!=filtered:
            previous=filtered
            for pair in ('()','[]','{}'): filtered=filtered.replace(pair,'')
        return f'balanced={int(not filtered)}\n'
    if family=='merge_intervals':
        numbers=list(map(int,value.split()));pairs=sorted(zip(numbers[::2],numbers[1::2]));merged=[]
        for start,end in pairs:
            if merged and start<=merged[-1][1]: merged[-1][1]=max(end,merged[-1][1])
            else: merged.append([start,end])
        return ''.join(f'{start}:{end}\n' for start,end in merged)
    raise ValueError('Unknown family')


def build():
    DEST.mkdir(exist_ok=True)
    cases=[];families=[]
    for family in FAMILIES:
        reference=program(family['body'],family.get('headers',''))
        folder=DEST/family['id'];folder.mkdir(exist_ok=True)
        (folder/'reference.c').write_text(reference)
        tests=[{'name':f'input_{i+1}','input_file':value,'expected_stdout':expected(family['id'],value)} for i,value in enumerate(family['inputs'])]
        families.append({'id':family['id'],'split':family['split'],'reference_sha256':sha256(reference.encode()).hexdigest()})
        for index in range(5):
            code=reference
            if index<4:
                before,after=family['changes'][index]
                if before not in code: raise ValueError(f"Mutation missing: {family['id']} {index+1}")
                code=code.replace(before,after,1)
            filename=f"{family['id']}/case-{index+1}.c";(DEST/filename).write_text(code)
            cases.append({'id':f"{family['id']}-{index+1}",'family':family['id'],'split':family['split'],
                'title':family['title'],'task':family['statement'],'materials':[{'id':family['id']+'-notes','version':'1','content':family['material']}],
                'code_path':filename,'code_sha256':sha256(code.encode()).hexdigest(),'public_tests':tests[:2],'private_tests':tests[2:],
                'initial_history':[],'hint_boundary':'仅提供概念、位置或局部下一步；不提供完整解答。',
                'expected_state':'correct_boundary' if index==4 else 'requires_revision',
                'failure_tag':f"{family['id']}:mutation-{index+1}" if index<4 else 'none',
                'source':'自主编写，合成代码状态；不是学生数据','license':'CC0-1.0'})
    (DEST/'cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2)+'\n')
    tracked=sorted(path for path in DEST.rglob('*') if path.is_file() and path.name!='manifest.json')
    files={str(path.relative_to(DEST)):sha256(path.read_bytes()).hexdigest() for path in tracked}
    manifest={'version':'1.0.0','frozen_at':'2026-11-01','families':families,'cases':len(cases),
        'split_counts':{split:sum(case['split']==split for case in cases) for split in ('development','validation','test')},
        'files':files,'scope':'自编文件处理任务；共享标准I/O样板，算法家族及其所有变体整体划分；没有真实学生参与。'}
    (DEST/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return manifest

if __name__=='__main__':
    manifest=build();print(json.dumps({key:manifest[key] for key in ('version','cases','split_counts')},ensure_ascii=False))
