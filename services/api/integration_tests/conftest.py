"""避免合成数据库测试误入正在演示的主库。"""
import os
import pytest

if os.environ.get('LABGUIDE_DB_NAME') != 'labguide_test':
    raise pytest.UsageError('Database integration tests require LABGUIDE_DB_NAME=labguide_test. Prepare it with deploy/prepare_test_database.py.')

# 默认不在集成检查中生成题目要点，避免改变各用例对模型调用次数的断言；专门的用例会单独开启。
os.environ.setdefault('LABGUIDE_EXERCISE_BRIEFS', '0')
