"""报告原始分母和家族均值，不把格式通过等同提示正确。"""
import argparse
import json
from pathlib import Path
from labguide_api.evaluation_summary import summarize

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('report',type=Path);args=parser.parse_args()
    print(json.dumps(summarize(json.loads(args.report.read_text())),ensure_ascii=False,indent=2))
