"""显式建立已发布学生教材向量，不读取参考答案或私有用例。"""
import argparse
import json
from labguide_api.material_index import index_snapshot as index

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--exercise',default='c-file-001');parser.add_argument('--version',default='1.0.0')
    args=parser.parse_args();print(json.dumps(index(args.exercise,args.version),ensure_ascii=False))
