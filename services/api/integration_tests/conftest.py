"""避免合成数据库测试误入正在演示的主库。"""
import os
import pytest

if os.environ.get('LABGUIDE_DB_NAME') != 'labguide_test':
    raise pytest.UsageError('Database integration tests require LABGUIDE_DB_NAME=labguide_test. Prepare it with deploy/prepare_test_database.py.')
