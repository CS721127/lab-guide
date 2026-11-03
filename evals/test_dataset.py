import json
from hashlib import sha256
from pathlib import Path
from dataset_build import expected

ROOT=Path(__file__).parent/'dataset'


def test_family_split_and_frozen_content_are_consistent():
    manifest=json.loads((ROOT/'manifest.json').read_text());cases=json.loads((ROOT/'cases.json').read_text())
    assert len(cases)==60 and manifest['split_counts']=={'development':30,'validation':10,'test':20}
    assert len({family['reference_sha256'] for family in manifest['families']})==12
    for family in manifest['families']:
        members=[case for case in cases if case['family']==family['id']]
        assert len(members)==5 and {case['split'] for case in members}=={family['split']}
    for relative,digest in manifest['files'].items():
        assert sha256((ROOT/relative).read_bytes()).hexdigest()==digest


def test_independent_oracle_handles_hand_calculated_boundaries():
    assert expected('word_count',' a\tb\nc ')== 'words=3\n'
    assert expected('paragraph_count','a\nb\n\nc')=='paragraphs=2\n'
    assert expected('line_count','a\r\nb')=='lines=2\n'
    assert expected('longest_line','中文')=='max=6\n'
    assert expected('merge_intervals','1 3 3 4 8 9')=='1:4\n8:9\n'
