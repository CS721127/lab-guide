"""修复凭据后显式恢复一家的健康状态；不清空请求或额度。"""
import argparse
from sqlalchemy import update
from labguide_api.database import app_engine
from labguide_api.llm_gateway import health

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider',choices=['google','groq','nvidia'],required=True)
    args=parser.parse_args()
    with app_engine().begin() as connection:
        connection.execute(update(health).where(health.c.provider==args.provider).values(blocked_reason=None,cooldown_until=None))
    print(args.provider+' 健康状态已显式恢复；已有用量与请求重放记录全部保留。')
