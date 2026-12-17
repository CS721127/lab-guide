"""仅执行固定的开发探针；不是向学生开放任意代码。"""
import json
import subprocess
from uuid import uuid4
from labguide_api.container_runner import IMAGE,docker,options,remove,run_code


def test_process_explosion_stops_at_pids_limit():
    code='''#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdio.h>
#include <signal.h>
int main(void){pid_t children[100];int n=0;for(;n<100;n++){pid_t p=fork();if(p<0)break;if(p==0){sleep(2);_exit(0);}children[n]=p;}
for(int i=0;i<n;i++){kill(children[i],SIGKILL);waitpid(children[i],0,0);}printf("%d\\n",n<32);return 0;}
'''
    # 固定 C17 配置需要显式启用 POSIX 声明。
    result=run_code('#define _POSIX_C_SOURCE 200809L\n'+code,[{'name':'fork_bound','input_file':'','expected_stdout':'1\n'}],reviewed_only=False)
    assert result['outcome']=='passed',result


def test_memory_exhaustion_is_bounded_and_identified():
    code='''#include <stdlib.h>
int main(void){volatile unsigned char *p=malloc(512UL*1024*1024);if(!p)return 2;for(size_t i=0;i<512UL*1024*1024;i+=4096)p[i]=1;return p[0];}'''
    result=run_code(code,[{'name':'memory_bound','input_file':'','expected_stdout':''}],reviewed_only=False)
    assert result['outcome']=='memory_limit_exceeded',result


def test_network_host_files_and_previous_run_files_are_unavailable():
    first='labguide-case-'+uuid4().hex;second='labguide-case-'+uuid4().hex
    try:
        docker('run',*options(first),IMAGE,'sh','-c','printf synthetic-canary > /tmp/other-user-canary')
        outcome=docker('run',*options(second),IMAGE,'sh','-ec',
            'test ! -e /tmp/other-user-canary; test ! -e /nonexistent-host-home/.env; test ! -e /var/run/docker.sock; test "$(wc -l < /proc/net/route)" -eq 1; test "$(id -u)" = 65534')
        assert outcome==b''
        state=json.loads(docker('inspect',second))[0]
        assert state['HostConfig']['NetworkMode']=='none' and state['HostConfig']['ReadonlyRootfs']
        assert state['HostConfig']['PidsLimit']==32 and state['HostConfig']['Memory']==128*1024*1024
        assert not state['Mounts']
    finally:
        remove(first);remove(second)


def test_real_socket_connection_is_blocked():
    code='''#include <sys/socket.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <stdio.h>
int main(void){int s=socket(AF_INET,SOCK_STREAM,0);if(s<0)return 2;struct sockaddr_in a={0};a.sin_family=AF_INET;a.sin_port=htons(443);inet_pton(AF_INET,"1.1.1.1",&a.sin_addr);int result=connect(s,(struct sockaddr*)&a,sizeof(a));close(s);puts(result<0?"blocked":"unexpected");return 0;}'''
    report=run_code(code,[{'name':'network_attempt','input_file':'','expected_stdout':'blocked\n'}],reviewed_only=False)
    assert report['outcome']=='passed',report
