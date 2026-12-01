"""Which of the build-up sim's moments are drawn for the benchmark (spec appendix 9, sections 5 and
8): 5 of each job per asset from the sim's last 30 days, further back where there are fewer."""

from jev_trader.benchmark.moments import Candidate, draw

WINDOW_AFTER = 1_000


def evaluations(asset, steps):
    return [Candidate(asset=asset, step=step, job="full_evaluation") for step in steps]


def drawn_steps(candidates):
    return [c.step for c in draw(candidates, seed=0, window_after=WINDOW_AFTER)]


def test_five_are_drawn_from_the_last_30_days_alone():
    candidates = evaluations("ASSET_01", range(900, 1_100, 10))

    steps = drawn_steps(candidates)

    assert len(steps) == 5
    assert all(step > WINDOW_AFTER for step in steps)
    assert steps == drawn_steps(candidates)  # the same every time


def test_an_asset_with_too_few_there_gives_its_latest_five():
    # Three in the last 30 days: the window reaches back to the fourth and fifth latest.
    candidates = evaluations("ASSET_01", [100, 200, 300, 900, 1_001, 1_002, 1_003])

    assert drawn_steps(candidates) == [300, 900, 1_001, 1_002, 1_003]


def test_an_asset_with_none_there_gives_its_latest_five():
    candidates = evaluations("ASSET_01", [100, 200, 300, 400, 500, 600])

    assert drawn_steps(candidates) == [200, 300, 400, 500, 600]


def test_an_asset_with_fewer_than_five_in_the_whole_sim_gives_all_it_has():
    assert drawn_steps(evaluations("ASSET_01", [100, 1_500])) == [100, 1_500]


def test_each_asset_and_job_reaches_back_on_its_own():
    candidates = evaluations("ASSET_01", range(1_001, 1_011)) + evaluations(
        "ASSET_02", [100, 200]
    )
    reviews = [
        Candidate(asset="ASSET_01", step=step, job="position_review")
        for step in range(500, 510)
    ]

    drawn = draw(candidates + reviews, seed=0, window_after=WINDOW_AFTER)

    assert len(drawn) == 5 + 2 + 5
    assert [c.step for c in drawn if c.asset == "ASSET_02"] == [100, 200]
    assert [c.step for c in drawn if c.job == "position_review"] == list(
        range(505, 510)
    )
