from stakeholder_mapper.mapper import Stakeholder, StakeholderMapper


def test_rank_stakeholders_alphabetical():
    stakeholders = [
        Stakeholder(name="Beta Corp", link="", snippet=""),
        Stakeholder(name="Alpha Corp", link="", snippet=""),
    ]
    ranked = StakeholderMapper.rank_stakeholders(stakeholders)
    assert [s.name for s in ranked] == ["Alpha Corp", "Beta Corp"]
