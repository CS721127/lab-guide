from labguide_api.contracts import Exercise
from labguide_api.course_import import build_sample_snapshot

def test_optional_concepts_do_not_change_legacy_frozen_snapshot():
    _,snapshot=build_sample_snapshot()
    assert Exercise.model_validate(snapshot).model_dump(mode='json')==snapshot
    annotated=Exercise.model_validate({**snapshot,'concepts':['file_io','edge_cases']})
    assert annotated.model_dump(mode='json')['concepts']==['file_io','edge_cases']
